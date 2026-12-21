"""The conversation a request carries, read and written by both sides of it.

One thread per request, shared: what the customer wrote before handing the request over is
the same thread our team answers in afterwards, not a copy of it. Who may read or write is
never decided here from a status or from knowing an identifier — it is asked of the same
services that decide whether that person may open the request at all, so a conversation
cannot become a second door into a request its reader was never allowed to see.
"""

import frappe

from nexgen_msp.utils import notifications
from nexgen_msp.utils.errors import NotFoundError, ValidationError

COMMENT = "MSP Request Comment"
REQUEST = "MSP Request"
DRAFT = "Draft"
CUSTOMER_APPROVAL = "Awaiting Customer Approval"
MAX_BODY = 4000

MSP = "MSP"
CUSTOMER = "Customer"

MENTION = "request_comment_mention"
FOR_CUSTOMER = "request_comment_for_customer"
FOR_OUR_TEAM = "request_comment_for_our_team"
BEFORE_HANDOVER = "request_comment_before_handover"


class RequestCommentService:
    # ------------------------------------------------------------------ access
    @staticmethod
    def _missing(name):
        """What a reader who may not see this request is told: the same as for one that never existed."""
        return NotFoundError(f"Request {name} does not exist.", "NOT_FOUND")

    @staticmethod
    def _reader(name):
        """The request, and which side of it the reader is on.

        Staff membership is read first and on its own: an account that also holds a customer
        role keeps the access its staff roles give it, rather than being narrowed to one
        company because of a second hat.
        """
        from nexgen_msp.api.internal.services.request_service import RequestService
        from nexgen_msp.api.portal.services.portal_service import PortalService
        from nexgen_msp.utils import access

        if not name:
            raise ValidationError("request is required.", "VALIDATION_ERROR")

        doc = frappe.db.get_value(
            REQUEST,
            name,
            ["name", "status", "customer", "requester", "source", "refused_by_customer"],
            as_dict=True,
        )

        if not doc:
            raise RequestCommentService._missing(name)

        if access.is_staff():
            RequestService._guard_internal()

            # a request still waiting for its own company's decision is not ours to read,
            # and neither is the conversation on it. Neither is one the company refused
            # before sending it: it never reached us, and the request page says so too
            if doc.status in (DRAFT, CUSTOMER_APPROVAL) or doc.refused_by_customer:
                raise RequestCommentService._missing(name)

            return doc, MSP

        try:
            PortalService._resolve_customer(doc.customer)
        except ValidationError:
            # a refusal that names the company would say that this request exists and whose
            # it is. Here it reads exactly like a request that was never written
            raise RequestCommentService._missing(name)

        # a draft is nobody's conversation yet: it has not been asked for
        if doc.status == DRAFT:
            raise RequestCommentService._missing(name)

        return doc, CUSTOMER

    # ------------------------------------------------------------------ who may be named
    TECHNICIAN = "MSP Technician"
    MOST_NAMED = 50

    @staticmethod
    def _linked_to(customer):
        """The accounts explicitly linked to this company, by both halves of a link.

        A link is a contact of the company and a permission to reach it. Either alone is
        half a link: an invitation that was never completed, or a permission left behind
        by one that was withdrawn.
        """
        declared = set(
            frappe.db.sql_list(
                """
                select distinct contact.user
                from `tabContact` contact
                join `tabDynamic Link` link on link.parent = contact.name
                where link.link_doctype = 'Customer'
                  and link.link_name = %s
                  and ifnull(contact.user, '') != ''
                """,
                customer,
            )
        )
        permitted = set(
            frappe.get_all(
                "User Permission",
                filters={"allow": "Customer", "for_value": customer},
                pluck="user",
            )
        )

        return declared.intersection(permitted)

    @staticmethod
    def _eligible(doc):
        """The accounts a comment on this request may name.

        The company is read from the request itself and never from what the browser sent,
        so no selection can reach outside it. Three ways in: whoever raised the request,
        anybody linked to its company, and our own technicians — those of them linked to no
        company at all. A technician who is linked to one belongs to that company and is
        nameable on its requests only, which the second way already covers.
        """
        from nexgen_msp.utils import access

        ours = {
            user
            for user in frappe.get_all(
                "Has Role",
                filters={"role": RequestCommentService.TECHNICIAN, "parenttype": "User"},
                pluck="parent",
            )
            if not access.customer_memberships(user)
        }
        wanted = RequestCommentService._linked_to(doc.customer) | ours | {doc.requester}
        wanted.discard(None)
        wanted.discard("")

        # until the company has handed the request to us, our people are not its readers and
        # nothing said on it may reach them: naming one would send them the whole message
        if doc.status in (DRAFT, CUSTOMER_APPROVAL) or doc.refused_by_customer:
            wanted = {user for user in wanted if not access.is_staff(user)}

        if not wanted:
            return set()

        # an account that can no longer sign in is nobody to write to
        return set(
            frappe.get_all(
                "User", filters={"name": ("in", list(wanted)), "enabled": 1}, pluck="name"
            )
        )

    @staticmethod
    def mentionable(request=None, search=None):
        """Who a comment on this request may name, for the composer to offer.

        Asked of the same door as the conversation itself, so a request the caller may not
        read answers about nobody — the way it answers about everything else.
        """
        doc, _side = RequestCommentService._reader(request)
        names = RequestCommentService._eligible(doc) - {frappe.session.user}

        if not names:
            return []

        rows = frappe.get_all(
            "User",
            filters={"name": ("in", list(names))},
            fields=["name", "full_name"],
            order_by="full_name asc",
        )
        needle = (search or "").strip().lower()

        if needle:
            rows = [
                row
                for row in rows
                if needle in (row.full_name or "").lower() or needle in row.name.lower()
            ]

        return [
            {
                "user": row.name,
                "full_name": row.full_name or row.name,
                "role": RequestCommentService._role_of(row.name),
            }
            for row in rows[: RequestCommentService.MOST_NAMED]
        ]

    @staticmethod
    def _checked_mentions(doc, mentions):
        """The accounts this comment really may name, asked again as it is written.

        What the composer was offered is never taken back on trust: a link withdrawn
        between the two is a selection that no longer qualifies. The refusal names nobody,
        so it cannot be used to ask whether an account exists.
        """
        if isinstance(mentions, str):
            mentions = frappe.parse_json(mentions) or []

        asked = list(
            dict.fromkeys(str(name).strip() for name in (mentions or []) if str(name or "").strip())
        )

        if not asked:
            return []

        allowed = RequestCommentService._eligible(doc)

        if any(name not in allowed for name in asked):
            raise ValidationError(
                "A mention names somebody this request cannot reach.", "VALIDATION_ERROR"
            )

        return asked

    @staticmethod
    def _mentioned(stored):
        """Who a message named, by their name today rather than one copied beside it."""
        names = frappe.parse_json(stored) if stored else []

        if not names:
            return []

        known = {
            row.name: row.full_name or row.name
            for row in frappe.get_all(
                "User", filters={"name": ("in", list(names))}, fields=["name", "full_name"]
            )
        }

        return [{"user": name, "full_name": known.get(name, name)} for name in names]

    # ------------------------------------------------------------------ reading
    PAGE = 50
    MOST = 200

    @staticmethod
    def thread(request=None, limit=None, before=None):
        """The conversation on this request, oldest first, one bounded page at a time.

        A thread that has run for months is read from its end: the latest page is what
        somebody opening the request is answering. `before` names the oldest message
        already read, and the page before it is answered — so every message stays
        reachable however long the conversation is, and no single answer is unbounded.
        """
        doc, side = RequestCommentService._reader(request)
        seen = {}
        page = min(max(1, frappe.utils.cint(limit) or RequestCommentService.PAGE), RequestCommentService.MOST)
        held = frappe.db.count(COMMENT, {"request": doc.name})
        rows = RequestCommentService._page(doc.name, page, before)

        return {
            "request": doc.name,
            "side": side,
            "may_post": True,
            "awaiting_customer_approval": doc.status == CUSTOMER_APPROVAL,
            "held": held,
            "earlier": RequestCommentService._earlier(doc.name, rows),
            "comments": [RequestCommentService._card(row, seen) for row in rows],
        }

    @staticmethod
    def _page(request, page, before):
        """The page of messages ending just before `before`, oldest first."""
        bound = ""
        values = {"request": request, "page": page}

        if before:
            # asked for within this conversation: a cursor from another request, or one
            # that names nothing, would answer with a window nobody asked for rather than
            # say that the question was wrong
            anchor = frappe.db.get_value(
                COMMENT, {"name": before, "request": request}, ["name", "creation"], as_dict=True
            )

            if not anchor:
                raise ValidationError(
                    "That message is not part of this conversation.", "VALIDATION_ERROR"
                )

            # the pair, not the instant: two messages written in the same second are
            # still two messages, and paging by time alone would skip one of them
            bound = "and (c.creation, c.name) < (%(creation)s, %(anchor)s)"
            values.update({"creation": anchor.creation, "anchor": anchor.name})

        rows = frappe.db.sql(
            f"""
            select c.name, c.author_user, c.author_name, c.author_side, c.body, c.mentions,
                   c.creation
            from `tabMSP Request Comment` c
            where c.request = %(request)s {bound}
            order by c.creation desc, c.name desc
            limit %(page)s
            """,
            values,
            as_dict=True,
        )

        return list(reversed(rows))

    @staticmethod
    def _earlier(request, rows):
        """How many messages are still behind the page just answered."""
        if not rows:
            return 0

        return frappe.db.sql(
            """
            select count(*)
            from `tabMSP Request Comment` c
            where c.request = %(request)s
              and (c.creation, c.name) < (%(creation)s, %(anchor)s)
            """,
            {"request": request, "creation": rows[0]["creation"], "anchor": rows[0]["name"]},
        )[0][0]

    @staticmethod
    def _card(row, seen=None):
        """One message as a reader sees it, named by the role of whoever wrote it.

        The role is read from the account, never copied beside the message: there is one
        place that says what somebody is, and a second copy of it would be wrong the day
        it changes.
        """
        seen = {} if seen is None else seen

        if row["author_user"] not in seen:
            seen[row["author_user"]] = RequestCommentService._role_of(row["author_user"])

        return {
            "name": row["name"],
            "author": row["author_user"],
            "author_name": row["author_name"] or row["author_user"],
            "side": row["author_side"],
            "role": seen[row["author_user"]],
            "body": row["body"],
            "mentions": RequestCommentService._mentioned(row.get("mentions")),
            "created_at": RequestCommentService._instant(row["creation"]),
        }

    # what somebody is, when they hold several: an account with both Technician and System
    # Admin is a System Admin, the way the person themselves would answer the question
    ROLES = (
        "MSP System Admin",
        "MSP Technician",
        "MSP Customer Manager",
        "MSP Customer Operator",
    )

    @staticmethod
    def _instant(value):
        """When it was written, as an instant and not as a reading of somebody's clock.

        The database keeps the site's own time with nothing said about which that is, so a
        reader in another country saw their own hour on somebody else's message.
        """
        from zoneinfo import ZoneInfo

        moment = frappe.utils.get_datetime(value)

        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=ZoneInfo(frappe.utils.get_system_timezone()))

        return moment.isoformat()

    @staticmethod
    def _role_of(user):
        """The highest role this account holds, read from the account itself."""
        from nexgen_msp.utils import access

        held = access.roles(user)

        for role in RequestCommentService.ROLES:
            if role in held:
                return role

        return None

    # ------------------------------------------------------------------ writing
    @staticmethod
    def post(request=None, body=None, idempotency_key=None, mentions=None):
        """Add one message to this request's conversation, once.

        The key the browser sends is what makes a retry a retry: a post that reached us and
        whose answer did not reach the browser comes back as the message it already wrote,
        rather than saying it again to everybody.
        """
        doc, side = RequestCommentService._reader(request)
        text = (body or "").strip()

        if not text:
            raise ValidationError("A comment cannot be empty.", "VALIDATION_ERROR")

        if len(text) > MAX_BODY:
            raise ValidationError(
                f"A comment is at most {MAX_BODY} characters.", "VALIDATION_ERROR"
            )

        key = (idempotency_key or "").strip()

        if not key:
            raise ValidationError("idempotency_key is required.", "VALIDATION_ERROR")

        named = RequestCommentService._checked_mentions(doc, mentions)

        author = frappe.session.user
        already = frappe.db.get_value(
            COMMENT, {"request": doc.name, "author_user": author, "idempotency_key": key}, "name"
        )

        if already:
            return RequestCommentService._written(already)

        comment = frappe.get_doc(
            {
                "doctype": COMMENT,
                "request": doc.name,
                "author_user": author,
                "author_name": frappe.db.get_value("User", author, "full_name") or author,
                "author_side": side,
                "body": text,
                "mentions": frappe.as_json(named) if named else None,
                "notification_rule": RequestCommentService._rule_for(doc, side),
                "idempotency_key": key,
            }
        )

        # two posts of the same intention can both find nothing above and both insert, so
        # the unique key is what really decides. A duplicate unique *field* raises
        # UniqueValidationError, a duplicate name DuplicateEntryError, and the savepoint
        # keeps the refusal from taking the rest of the transaction with it
        savepoint = "request_comment"
        frappe.db.savepoint(savepoint)

        try:
            comment.insert(ignore_permissions=True)
        except (frappe.exceptions.DuplicateEntryError, frappe.exceptions.UniqueValidationError):
            frappe.db.rollback(save_point=savepoint)
            written = frappe.db.get_value(
                COMMENT,
                {"request": doc.name, "author_user": author, "idempotency_key": key},
                "name",
            )

            # the same key under another request or another author is not this comment,
            # and answering with it would hand somebody else's words back
            if not written:
                raise

            return RequestCommentService._written(written)

        # the message is on the record before anybody is told about it, and a mail that
        # cannot be queued never takes it back off. `notified` is written in the same
        # transaction as the message itself — it is a field of it — so a send that never
        # happened leaves a row saying so, and `deliver_owed` finds it later
        frappe.db.commit()
        RequestCommentService._deliver(doc, comment)

        return RequestCommentService._written(comment.name)

    @staticmethod
    def _deliver(doc, comment):
        """Tell the other side, and write it down only once that has actually been done.

        A send nobody could hand to the queue leaves the message owed, which is what makes
        it come back. Nobody to tell is settled, not owed: there is no mail to recover.

        The message's own row is held first. The send that follows a post and the sweep
        that comes round for what is owed can meet on the same comment, and both would
        have read "nobody told yet" before either had queued anything — one message,
        two mails. Whoever takes the row sends; the other waits, reads that it is done
        and goes away.
        """
        # the state is read by the locking statement itself. A plain read after the wait
        # would be served the transaction's own snapshot, which still says nobody has been
        # told — the lock would be taken correctly and the decision made on stale news
        held = frappe.db.sql(
            "select notified from `tabMSP Request Comment` where name = %s for update",
            comment.name,
            as_dict=True,
        )

        if held and held[0].notified:
            return True

        if not RequestCommentService._tell(doc, comment):
            # nothing of ours was written, and the row is let go rather than held for the
            # rest of a sweep that still has other messages to deliver
            frappe.db.commit()

            return False

        frappe.db.set_value(COMMENT, comment.name, "notified", 1, update_modified=False)
        frappe.db.commit()

        return True

    @staticmethod
    def deliver_owed(limit=50):
        """Every comment whose notification never went out, tried again.

        A process that stops between writing a message and handing it to the mail queue
        leaves the message on the record and nobody told. Replaying is safe: each send is
        identified by the comment itself, so the queue recognises one it already holds and
        nobody is written to twice.
        """
        # no age cuts a message off from the notification it is owed: an outage that lasts
        # a week ends with the week's messages told, not with them quietly dropped
        owed = frappe.get_all(
            COMMENT,
            filters={"notified": 0},
            fields=["name", "request"],
            order_by="creation asc",
            limit_page_length=limit,
        )
        done = 0

        for row in owed:
            request = frappe.db.get_value(
                REQUEST,
                row["request"],
                ["name", "status", "customer", "requester", "refused_by_customer"],
                as_dict=True,
            )

            if not request:
                continue

            try:
                # the listing above opened this transaction's snapshot, and everything read
                # after it would be served from that instant — including the delivery
                # history, which another worker may have written to since. Each delivery
                # starts its own transaction so that what it reads is what is committed
                frappe.db.commit()
                RequestCommentService._deliver(request, frappe.get_doc(COMMENT, row["name"]))
                done += 1
            except Exception:
                # never rolled back: this runs inside whatever else the tick is doing, and
                # undoing that to report one mail would cost more than the mail
                frappe.log_error(
                    title="MSP comment notification could not be sent",
                    message=frappe.get_traceback(),
                )

        return {"owed": len(owed), "sent": done}

    @staticmethod
    def _written(name):
        row = frappe.db.get_value(
            COMMENT,
            name,
            ["name", "author_user", "author_name", "author_side", "body", "mentions", "creation"],
            as_dict=True,
        )

        return RequestCommentService._card(row)

    # ------------------------------------------------------------------ telling
    @staticmethod
    def _rule_for(doc, side):
        """Which notification a comment written now is, decided now and kept.

        While the request is still waiting for its own company's decision, or once that
        company has refused it, it has not reached us at all: the message stays inside the
        company under a rule declared with no copy source, so no policy can put one of our
        addresses on it. What the request becomes afterwards does not change what this
        message was.
        """
        if doc.status == CUSTOMER_APPROVAL or doc.refused_by_customer:
            return BEFORE_HANDOVER

        return FOR_OUR_TEAM if side == CUSTOMER else FOR_CUSTOMER

    @staticmethod
    def _tell(doc, comment):
        """Everybody the other side of this conversation, and never its author.

        Answers whether this message is settled: handed over, owed to nobody, or stopped by
        an administrator. Only a send that failed leaves it owed, because only that is worth
        coming back for.
        """
        from nexgen_msp.api.internal.services import notification_registry as registry
        from nexgen_msp.api.internal.services.notification_settings_service import (
            NotificationSettingsService,
        )

        rule_key = comment.notification_rule or RequestCommentService._rule_for(
            doc, comment.author_side
        )
        addresses = (
            RequestCommentService._our_team()
            if rule_key == FOR_OUR_TEAM
            else RequestCommentService._company_side(doc)
        )
        template = registry.rule(rule_key)["template_name"]

        # an administrator who switched this notification off decided something; a message
        # written while it is off is answered, not held back to go out in a heap the day
        # somebody switches it on again. That decision is about this notification only: a
        # person named in the message is a separate one, judged below
        current = NotificationSettingsService.effective(rule_key)
        switched_off = bool(current and not current.get("enabled"))

        if switched_off:
            NotificationSettingsService._write_audit(
                action="Skipped",
                rule=rule_key,
                rule_revision=current.get("revision"),
                business_doctype=REQUEST,
                business_name=doc.name,
                reason_code="rule_disabled",
                detail="A comment was written while this notification was switched off.",
            )

        told = RequestCommentService._already_told(comment, f"comment:{comment.name}")
        recipients = (
            []
            if switched_off
            else [
                address
                for address in dict.fromkeys(addresses)
                if address and address != comment.author_user and address not in told
            ]
        )
        named = RequestCommentService._named_to_tell(doc, comment)
        named_rule = NotificationSettingsService.effective(MENTION)

        # naming somebody switched off is as decided as any other notification switched off,
        # and the person named then hears about the comment like everybody else
        if named and named_rule and not named_rule.get("enabled"):
            named = []

        # a person who is named is told so, once: the mail that says they were named is the
        # whole comment as well, so it replaces the ordinary one rather than following it
        recipients = [address for address in recipients if address not in named]

        # nobody left to write to: either this message was addressed to its own author, or
        # an earlier attempt already handed every address of it to the queue
        if not recipients and not named:
            return True

        context = RequestCommentService._context(doc, comment)
        handed = True

        if recipients:
            handed = notifications.send(
                template,
                recipients,
                context,
                reference_doctype=REQUEST,
                reference_name=doc.name,
                occurrence=f"comment:{comment.name}",
                # nobody is told about their own comment, including by a copy policy that
                # happens to resolve to them — nor anybody a previous attempt at this same
                # comment already handed to the queue, which is what makes a retry a retry
                exclude=[comment.author_user, *told],
            )

        if named:
            # the mention is its own delivery, so a comment whose first mail went out and
            # whose mentions did not is owed only what is missing
            already = RequestCommentService._already_told(comment, f"mention:{comment.name}")
            left = [address for address in named if address not in already]

            if left:
                handed = (
                    notifications.send(
                        registry.rule(MENTION)["template_name"],
                        left,
                        context,
                        reference_doctype=REQUEST,
                        reference_name=doc.name,
                        occurrence=f"mention:{comment.name}",
                        exclude=[comment.author_user, *already],
                    )
                    and handed
                )

        return handed

    @staticmethod
    def _named_to_tell(doc, comment):
        """The people this message named, who are still somebody it may name.

        Eligibility is asked again here rather than trusted from the moment the message was
        written: a link withdrawn in between takes the mail with it.
        """
        named = [row["user"] for row in RequestCommentService._mentioned(comment.get("mentions"))]

        if not named:
            return []

        allowed = RequestCommentService._eligible(doc)

        return [
            address
            for address in dict.fromkeys(named)
            if address in allowed and address != comment.author_user
        ]

    @staticmethod
    def _already_told(comment, occurrence):
        """Addresses an earlier attempt at this delivery already handed to the mail queue.

        A send that fell over halfway leaves the first messages queued and the rest owed.
        Only a delivery that certainly never left is tried again: an unconfirmed one may
        well be sitting in the queue, and sending it twice to find out is how one message
        becomes two.
        """
        return frappe.get_all(
            "MSP Notification Dispatch",
            filters={
                "event_occurrence_key": f"event:{occurrence}",
                "status": ("!=", "Failed"),
            },
            pluck="recipient",
        )

    @staticmethod
    def _our_team():
        from nexgen_msp.api.portal.services.portal_service import PortalService

        return PortalService._our_team()

    @staticmethod
    def _company_side(doc):
        """The company's own people on this request: who raised it and who may decide it."""
        from nexgen_msp.api.internal.services.request_service import RequestService
        from nexgen_msp.api.portal.services.portal_service import PortalService

        record = frappe.get_doc(REQUEST, doc.name)

        return list(RequestService._people_to_tell(record)) + list(
            PortalService._approvers_of(record)
        )

    @staticmethod
    def _context(doc, comment):
        side = RequestCommentService._role_of(comment.author_user) or (
            "Nexgen MSP" if comment.author_side == MSP else "Customer"
        )

        return {
            "request": doc.name,
            "author": comment.author_name or comment.author_user,
            "author_side": side,
            "commented_at": frappe.utils.format_datetime(comment.creation),
            "comment_body": frappe.utils.escape_html(comment.body).replace("\n", "<br>"),
            "summary": notifications.summary_table(
                [
                    ("Request", doc.name),
                    ("Comment from", f"{comment.author_name or comment.author_user} ({side})"),
                    ("Written", frappe.utils.format_datetime(comment.creation)),
                ]
            ),
            "link": notifications.portal_url(f"/requests/{doc.name}"),
        }
