"""13 Dec (user): Sales may Replace / Remove a PO after the freeze and delete an indent, in every city."""
from core.auth import User
from core.schema import ROLE_OWNER, ROLE_OWNER_FULL, ROLE_SALES, ROLE_WAREHOUSE


def test_who_fixes_pos_and_deletes_indents():
    for role, ok in ((ROLE_SALES, True), (ROLE_OWNER, True), (ROLE_OWNER_FULL, True), (ROLE_WAREHOUSE, False)):
        u = User("x@y.com", "X", role, cities=["PTP Chennai"])
        assert u.can_fix_po is ok and u.can_delete_indent is ok, role
    assert not User("x@y.com", "X", ROLE_SALES).is_owner     # still not an owner anywhere else
