"""#53: naming somebody in a request's conversation, and everybody it must not offer.

The picker is the easy half. The half that matters is the boundary: the company is read
from the saved request, never from what the browser sent, and what the composer offered is
asked again when the comment is written and again before the mail leaves. A link withdrawn
between any two of those moments takes the mention with it.
"""

from unittest.mock import patch

import frappe

from nexgen_msp.api.internal.services.request_comment_service import RequestCommentService
from nexgen_msp.utils import notifications
from nexgen_msp.utils.errors import ValidationError

from .test_request_comments import CommentCase

COMMENT = "MSP Request Comment"
DISPATCH = "MSP Notification Dispatch"
MENTION = "request_comment_mention"


class MentionCase(CommentCase):
    def setUp(self):
        super().setUp()
        # somebody of the company who is neither the requester nor an approver, so the only
        # mail they can receive is the one for being named
        self.colleague = self.make_account(
            "customer", "MSP Customer Operator", self.customer, suffix=f"mc{self.tag[:3]}"
        )
        self.elsewhere = self.make_customer(f"EL{self.tag[:4]}")
        self.stranger = self.make_account(
            "customer", "MSP Customer Manager", self.elsewhere, suffix=f"ms{self.tag[:3]}"
        )

    def live(self):
        """A request of our customer, approved, so both sides may read its conversation."""
        return self.approved(self.raise_as(self.asker))

    def offered(self, user, request, search=None):
        return {
            row["user"]
            for row in self.as_user(
                user, lambda: RequestCommentService.mentionable(request=request, search=search)
            )
        }

    def name(self, user, request, mentions, key=None):
        out = self.as_user(
            user,
            lambda: RequestCommentService.post(
                request=request,
                body="Can you confirm the end date?",
                idempotency_key=key or frappe.generate_hash(length=12),
                mentions=mentions,
            ),
        )
        self.written.append(out["name"])

        return out

    def mailed(self, request):
        return {
            row.recipient
            for row in frappe.get_all(
                DISPATCH, filters={"business_name": request, "rule": MENTION}, fields=["recipient"]
            )
            if row.recipient
        }

    def told_as_usual(self, request):
        return {
            row.recipient
            for row in frappe.get_all(
                DISPATCH,
                filters={
                    "business_name": request,
                    "rule": ("in", ("request_comment_for_our_team", "request_comment_for_customer")),
                },
                fields=["recipient"],
            )
            if row.recipient
        }

    def unlink(self, user, customer):
        """Withdraw the permission half of a link, as revoking access does."""
        for row in frappe.get_all(
            "User Permission", filters={"user": user, "allow": "Customer", "for_value": customer}
        ):
            frappe.delete_doc("User Permission", row.name, ignore_permissions=True, force=True)

        frappe.db.commit()
        frappe.clear_cache(user=user)

    def link(self, user, customer):
        from nexgen_msp.utils import permissions
        permissions.ensure_customer_contact(frappe.get_doc("User", user), customer)
        permissions.add_customer_permission(user, customer)
        frappe.db.commit()
        frappe.clear_cache(user=user)


class TestWhoTheComposerOffers(MentionCase):
    def test_only_the_company_members_are_offered(self):
        name = self.live()

        offered = self.offered(self.asker, name)

        self.assertIn(self.colleague, offered)
        self.assertIn(self.approver, offered)
        self.assertNotIn(self.tech, offered, "a staff role is not company membership")
        self.assertNotIn(self.stranger, offered)
        self.assertNotIn(self.asker, offered, "nobody is offered their own name")

    def test_another_company_is_hidden_from_our_own_staff_too(self):
        name = self.live()

        offered = self.offered(self.tech, name)

        self.assertIn(self.colleague, offered)
        self.assertNotIn(self.stranger, offered)

    def test_an_empty_search_and_an_exact_name_respect_the_same_boundary(self):
        name = self.live()
        exact = frappe.db.get_value("User", self.stranger, "full_name")

        self.assertNotIn(self.stranger, self.offered(self.asker, name, search=""))
        self.assertNotIn(self.stranger, self.offered(self.asker, name, search=exact))

    def test_a_technician_linked_to_a_company_is_offered_on_its_requests_only(self):
        """Rare, but a staff account attached to one company is that company's."""
        doc = frappe.get_doc("User", self.second_tech)
        doc.append("roles", {"role": "MSP Customer Manager"})
        doc.save(ignore_permissions=True)
        frappe.get_doc(
            {
                "doctype": "User Permission",
                "user": self.second_tech,
                "allow": "Customer",
                "for_value": self.elsewhere,
            }
        ).insert(ignore_permissions=True)
        contact = frappe.get_doc(
            {
                "doctype": "Contact",
                "first_name": "ZZTEST Elsewhere Tech",
                "user": self.second_tech,
                "links": [{"link_doctype": "Customer", "link_name": self.elsewhere}],
            }
        ).insert(ignore_permissions=True)
        self.track("Contact", contact.name)
        frappe.db.commit()
        frappe.clear_cache(user=self.second_tech)

        name = self.live()

        self.assertNotIn(self.second_tech, self.offered(self.asker, name))
        self.assertNotIn(self.tech, self.offered(self.asker, name), "unlinked staff are not company mentions")
        self.link(self.tech, self.customer)
        self.assertIn(self.tech, self.offered(self.asker, name))


class TestWhatIsAcceptedWhenTheCommentIsWritten(MentionCase):
    def test_an_unlinked_global_technician_is_refused(self):
        name = self.live()
        with self.assertRaises(ValidationError):
            self.name(self.asker, name, [self.tech])

    def test_a_requester_whose_membership_was_revoked_is_not_mentionable(self):
        name = self.live()
        self.unlink(self.asker, self.customer)
        self.assertNotIn(self.asker, self.offered(self.colleague, name))
        with self.assertRaises(ValidationError):
            self.name(self.colleague, name, [self.asker])

    def test_a_name_from_another_company_is_refused(self):
        name = self.live()

        with self.assertRaises(ValidationError) as caught:
            self.name(self.asker, name, [self.stranger])

        self.assertNotIn(self.stranger, caught.exception.message, "the refusal names nobody")
        self.assertEqual(
            frappe.db.count(COMMENT, {"request": name, "author_user": self.asker}), 0
        )

    def test_an_account_that_does_not_exist_is_refused(self):
        name = self.live()

        with self.assertRaises(ValidationError):
            self.name(self.asker, name, ["zztest.nobody@example.invalid"])

    def test_an_account_that_can_no_longer_sign_in_is_refused(self):
        name = self.live()
        frappe.db.set_value("User", self.colleague, "enabled", 0)
        frappe.db.commit()

        try:
            self.assertNotIn(self.colleague, self.offered(self.asker, name))

            with self.assertRaises(ValidationError):
                self.name(self.asker, name, [self.colleague])
        finally:
            frappe.db.set_value("User", self.colleague, "enabled", 1)
            frappe.db.commit()

    def test_the_same_name_twice_is_kept_once_and_read_back_by_name(self):
        name = self.live()

        written = self.name(self.asker, name, [self.colleague, self.colleague])

        self.assertEqual([row["user"] for row in written["mentions"]], [self.colleague])
        thread = self.thread(self.asker, name)
        self.assertEqual(
            [row["user"] for row in thread["comments"][-1]["mentions"]], [self.colleague]
        )


class TestWhoIsWrittenTo(MentionCase):
    def test_somebody_named_who_would_hear_nothing_otherwise_is_written_to(self):
        name = self.live()

        self.name(self.asker, name, [self.colleague])

        self.assertIn(self.colleague, self.mailed(name))

    def test_somebody_who_already_receives_the_comment_is_told_they_were_named(self):
        name = self.live()
        self.link(self.tech, self.customer)

        self.name(self.asker, name, [self.tech, self.colleague])

        mailed = self.mailed(name)
        self.assertIn(self.colleague, mailed)
        self.assertIn(self.tech, mailed, "named, so the mail says so")
        self.assertNotIn(self.tech, self.told_as_usual(name), "and it is the only mail they get")

    def test_a_mention_switched_off_leaves_the_person_with_the_ordinary_mail(self):
        name = self.live()
        self.link(self.tech, self.customer)
        frappe.db.set_value("MSP Notification Rule", MENTION, "enabled", 0)
        frappe.db.commit()

        try:
            self.name(self.asker, name, [self.tech])
        finally:
            frappe.db.set_value("MSP Notification Rule", MENTION, "enabled", 1)
            frappe.db.commit()

        self.assertNotIn(self.tech, self.mailed(name))
        self.assertIn(self.tech, self.told_as_usual(name))

    def test_a_link_withdrawn_after_the_comment_was_written_takes_the_mail_with_it(self):
        name = self.live()

        with patch.object(notifications, "send", return_value=False):
            written = self.name(self.asker, name, [self.colleague])

        self.assertEqual(frappe.db.get_value(COMMENT, written["name"], "notified"), 0)
        self.unlink(self.colleague, self.customer)

        RequestCommentService.deliver_owed()

        self.assertNotIn(self.colleague, self.mailed(name))


class TestWhatTheReviewClaims(MentionCase):
    def test_a_technician_is_not_offered_on_a_request_not_yet_handed_to_us(self):
        name = self.raise_as(self.asker)
        self.link(self.tech, self.customer)

        self.assertEqual(
            frappe.db.get_value("MSP Request", name, "status"), "Awaiting Customer Approval"
        )
        self.assertNotIn(self.tech, self.offered(self.asker, name))

    def test_naming_a_technician_before_hand_over_mails_them_nothing(self):
        name = self.raise_as(self.asker)
        self.link(self.tech, self.customer)

        try:
            self.name(self.asker, name, [self.tech])
        except ValidationError:
            pass

        self.assertNotIn(self.tech, self.mailed(name))

    def test_a_cap_on_the_list_hides_people_only_when_no_search_is_sent(self):
        name = self.live()
        everyone = self.offered(self.asker, name)
        self.assertGreater(len(everyone), 1)
        last = sorted(everyone)[-1]
        last_name = frappe.db.get_value("User", last, "full_name")

        with patch.object(RequestCommentService, "MOST_NAMED", 1):
            self.assertEqual(len(self.offered(self.asker, name)), 1)
            self.assertIn(last, self.offered(self.asker, name, search=last_name))

    def test_a_mention_is_sent_even_when_the_ordinary_notification_is_switched_off(self):
        name = self.live()
        frappe.db.set_value("MSP Notification Rule", "request_comment_for_our_team", "enabled", 0)
        frappe.db.commit()

        try:
            self.name(self.asker, name, [self.colleague])
        finally:
            frappe.db.set_value(
                "MSP Notification Rule", "request_comment_for_our_team", "enabled", 1
            )
            frappe.db.commit()

        self.assertIn(self.colleague, self.mailed(name))
