//! Durable revocation obligations; independent of the selected transport.
use super::ApiResult;
use rusqlite::{params, Connection, OptionalExtension};

pub(super) fn mark(c: &Connection, space: i64, user: i64) -> rusqlite::Result<()> {
    c.execute(
        "UPDATE sfu_admissions SET revoked=1 WHERE space=?1 AND user=?2",
        params![space, user],
    )?;
    Ok(())
}
pub(super) fn mark_expired(c: &Connection, t: i64) -> rusqlite::Result<()> {
    c.execute("UPDATE sfu_admissions SET revoked=1 WHERE revoked=0 AND NOT EXISTS (SELECT 1 FROM calls x JOIN users u ON u.id=x.user JOIN members m ON m.user=x.user AND m.space=COALESCE((SELECT parent FROM channels WHERE space=x.space),x.space) WHERE x.space=sfu_admissions.space AND x.user=sfu_admissions.user AND x.expires>?1 AND u.expires>?1)",[t])?;
    Ok(())
}
pub(super) fn pending(c: &Connection, space: i64) -> ApiResult<bool> {
    Ok(c.query_row(
        "SELECT 1 FROM sfu_admissions WHERE space=?1 AND revoked=1 LIMIT 1",
        [space],
        |r| r.get::<_, i64>(0),
    )
    .optional()?
    .is_some())
}
