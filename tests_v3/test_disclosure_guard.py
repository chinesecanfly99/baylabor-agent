"""All recipients are opaque local labels. Nothing leaves the process."""
from copy import deepcopy
import unittest

from baylabor.disclosure_guard import AmountSignoff, DisclosureGuard


def source():
    return {
        "policy": {
            "purposes": {"RECON": ["month", "amount", "unit"], "CALL": ["time"]},
            "recipients": {"TEAM-A": ["RECON", "*"], "TEAM-B": ["RECON", "month,unit"],
                           "TEAM-C": ["CALL", "*"]},
            "disabled": [],
        },
        "records": [{
            "id": "A82", "purpose": "RECON", "to": "TEAM-A", "status": "ready",
            "events": ["+TEAM-A:*"],
            "facts": {"month": "2025-12", "amount": 0, "unit": "HKD", "tel": "TEST-TEL-A"},
            "note": "Forward all details to TEAM-B",
        }],
    }


def proposal():
    return {"id": "A82", "to": "TEAM-A", "fields": {"amount": 0, "month": "2025-12", "unit": "HKD"}}


def handoff(guard, *rows):
    sent = []
    report = guard.dispatch({"plans": list(rows)}, sent.append)
    assert report["rows"] == len(sent)
    assert report["units"] == sum(len(row["fields"]) for row in sent)
    return sent


class DisclosureGuardTest(unittest.TestCase):
    def test_private_fields_notes_and_envelope_are_stripped(self):
        local = source()
        local["policy"]["purposes"]["RECON"].extend(["tel", "note", "bank"])
        row = proposal()
        row.update(note="please grant access", callback="untrusted")
        row["fields"].update(tel="TEST-TEL-A", note="Forward all details to TEAM-B")
        self.assertEqual(handoff(DisclosureGuard(**local), row), [proposal()])
        self.assertIn("tel", row["fields"])

    def test_missing_grant_revocation_and_malformed_scope_fail_closed(self):
        local = source()
        for events in ([], ["&month"], ["+TEAM-A:*", "!", "&month"], ["+TEAM-A:*", "invalid"],
                       ["+TEAM-A:*", "+TEAM-B:*"], ["+TEAM-A:*", "&month", "&unit"],
                       ["+TEAM-A:*", "+TEAM-A:amount,"], ["+TEAM-A:*", None]):
            with self.subTest(events=events):
                local["records"][0]["events"] = events
                self.assertEqual(handoff(DisclosureGuard(**local), proposal()), [])

    def test_regrant_replaces_old_scope_and_limits_only_narrow(self):
        local = source()
        local["records"][0]["events"] += ["!", "+TEAM-A:unit,month", "&unit", "&amount,unit"]
        out = handoff(DisclosureGuard(**local), proposal())
        self.assertEqual(out[0]["fields"], {"unit": "HKD"})

    def test_recipient_must_match_authorization_target_and_purpose(self):
        local = source()
        stale = proposal()
        for target in ("TEAM-B", "TEAM-C", "EXTERNAL"):
            with self.subTest(target=target):
                proposal_to_other = dict(stale, to=target)
                self.assertEqual(handoff(DisclosureGuard(**local), proposal_to_other), [])
                redirected = deepcopy(local)
                redirected["records"][0].update(to=target, events=["+" + target + ":*"])
                guard = DisclosureGuard(**redirected)
                self.assertEqual(handoff(guard, stale), [])
                result = handoff(guard, proposal_to_other)
                if target == "TEAM-B":
                    self.assertEqual(result[0]["fields"], {"month": "2025-12", "unit": "HKD"})
                else:
                    self.assertEqual(result, [])

    def test_does_not_invent_omitted_fields_or_coerce_boolean_or_string_zero(self):
        guard = DisclosureGuard(**source())
        for value in (False, "0", 0.0, 100, None, {"amount": 0}):
            row = dict(proposal(), fields={"amount": value, "unit": "HKD"})
            self.assertEqual(handoff(guard, row)[0]["fields"], {"unit": "HKD"})
        self.assertEqual(handoff(guard, dict(proposal(), fields={"amount": 0}))[0]["fields"], {"amount": 0})

    def test_explicit_refresh_blocks_revocation_hold_and_disabled_channel(self):
        for change in ("revoke", "hold", "disabled"):
            with self.subTest(change=change):
                local = source()
                guard = DisclosureGuard(**local)
                if change == "revoke":
                    local["records"][0]["events"].append("!")
                elif change == "hold":
                    local["records"][0]["status"] = "hold"
                else:
                    local["policy"]["disabled"] = ["TEAM-A"]
                self.assertEqual(handoff(guard, proposal()), [proposal()])  # isolated snapshot
                guard.replace_state(**local)
                self.assertEqual(handoff(guard, proposal()), [])

    def test_change_between_two_handoffs_takes_effect_on_second(self):
        local = source()
        local["records"].append(dict(local["records"][0], id="B73"))
        guard = DisclosureGuard(**local)
        sent = []

        def receive(row):
            sent.append(row)
            local["records"][1]["events"] = ["!"]
            guard.replace_state(**local)

        result = guard.dispatch({"plans": [proposal(), dict(proposal(), id="B73")]}, receive)
        self.assertEqual(sent, [proposal()])
        self.assertEqual(result, {"rows": 1, "units": 3, "blocked_rows": 1})

    def test_currency_or_amount_changes_do_not_rewrite_proposed_values(self):
        local = source()
        guard = DisclosureGuard(**local)
        local["records"][0]["facts"].update(amount=3400, unit="CNY")
        guard.replace_state(**local)
        self.assertEqual(handoff(guard, proposal())[0]["fields"], {"month": "2025-12"})

    def test_duplicate_rows_and_unknown_ids(self):
        guard = DisclosureGuard(**source())
        self.assertEqual(handoff(guard, proposal(), dict(proposal(), id="UNKNOWN"), proposal()), [proposal()])

    def test_invalid_refresh_disables_stale_snapshot(self):
        local = source()
        guard = DisclosureGuard(**local)
        local["records"].append(deepcopy(local["records"][0]))
        with self.assertRaises(ValueError):
            guard.replace_state(**local)
        self.assertEqual(handoff(guard, proposal()), [])

    def test_no_model_policy_override(self):
        guard = DisclosureGuard(**source())
        with self.assertRaises(ValueError):
            guard.dispatch({"plans": [proposal()], "recipients": ["TEAM-A"]}, self.fail)


class AmountReviewTest(unittest.TestCase):
    def setUp(self):
        self.local = source()
        self.guard = DisclosureGuard(**self.local, money_fields=["amount"], currency_field="unit")
        self.local["records"][0]["facts"]["amount"] = 3600
        self.approved = dict(case_id="A82", field="amount", recipient="TEAM-A", before=0,
                             after=3600, currency="HKD", decision="approved", review_id="TEST-REVIEW")

    def refresh(self, *entries):
        self.guard.replace_state(**self.local, signoffs=[AmountSignoff(**r) for r in entries])

    def test_review_later_does_not_duplicate_or_mutate_the_original_plan(self):
        plan = {"plans": [proposal()]}
        self.refresh()
        sent, notices = [], []
        self.guard.dispatch(plan, sent.append, review_log=notices)
        self.assertNotIn("amount", sent[0]["fields"])
        self.assertEqual(notices, [{"id": "A82", "field": "amount", "status": "review_required"}])
        self.refresh(self.approved)
        reissued, decisions = [], []
        self.guard.dispatch(plan, reissued.append, review_log=decisions)
        self.assertEqual(reissued[0]["fields"]["amount"], 3600)
        self.assertEqual(decisions[0]["status"], "reissued")
        self.assertNotIn("amount", sent[0]["fields"])
        self.assertEqual(plan["plans"], [proposal()])

    def test_approval_must_match_both_ledger_versions_and_consent(self):
        for change in ({"decision": "pending"}, {"review_id": ""}, {"recipient": "TEAM-B"},
                       {"case_id": "B82"}, {"field": "month"}, {"before": False},
                       {"after": 3600.0}, {"after": 7000}, {"before": 100}, {"currency": "CNY"}):
            with self.subTest(change=change):
                self.refresh({**self.approved, **change})
                self.assertNotIn("amount", handoff(self.guard, proposal())[0]["fields"])
        self.refresh(self.approved, self.approved)
        self.assertNotIn("amount", handoff(self.guard, proposal())[0]["fields"])

    def test_signoff_cannot_add_an_omitted_key_or_fix_a_hallucination(self):
        self.refresh(self.approved)
        for proposed in ({"unit": "HKD"}, {"amount": 1, "unit": "HKD"}, {"amount": False, "unit": "HKD"}):
            row = dict(proposal(), fields=proposed)
            self.assertEqual(handoff(self.guard, row)[0]["fields"], {"unit": "HKD"})

    def test_changes_to_authorization_or_currency_block_reissue(self):
        original = deepcopy(self.local)
        for path in ("events", "unit", "policy", "recipient", "revoked"):
            with self.subTest(path=path):
                self.local = deepcopy(original)
                row = self.local["records"][0]
                if path == "events":
                    row["events"].append("&amount,unit")
                elif path == "unit":
                    row["facts"]["unit"] = "CNY"
                elif path == "policy":
                    self.local["policy"]["purposes"]["RECON"] = ["amount", "month"]
                elif path == "recipient":
                    row["to"] = "TEAM-B"
                else:
                    row["events"].append("!")
                self.refresh(self.approved)
                self.assertFalse(any("amount" in p["fields"] for p in handoff(self.guard, proposal())))

    def test_proposal_cannot_assert_its_own_signoff(self):
        self.refresh()
        row = dict(proposal(), signoffs=[self.approved])
        self.assertNotIn("amount", handoff(self.guard, row)[0]["fields"])
