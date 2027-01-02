//! Room-scoped message metadata. Caller has authenticated and checked membership.
use super::*;

const EMOJI: &[&str] = &["👍", "❤️", "😂", "🎉", "😮"];
const MAX_PINS: i64 = 30;

pub(super) fn schema(c: &Connection) -> rusqlite::Result<()> {
    c.execute_batch(
        "CREATE TABLE IF NOT EXISTS message_reactions(
            message INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
            user INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            emoji TEXT NOT NULL, PRIMARY KEY(message,user,emoji));
         CREATE TABLE IF NOT EXISTS message_pins(
            message INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
            pinned_at INTEGER NOT NULL);",
    )
}

pub(super) fn decorate(c: &Connection, user: i64, mut message: Value) -> ApiResult<Value> {
    let id = message["id"]
        .as_i64()
        .ok_or_else(|| bad("invalid message id"))?;
    let mut statement = c.prepare(
        "SELECT emoji, COUNT(*), MAX(user=?2) FROM message_reactions
         WHERE message=?1 GROUP BY emoji ORDER BY emoji",
    )?;
    let rows = statement.query_map(params![id, user], |r| {
        Ok(json!({"emoji":r.get::<_,String>(0)?,"count":r.get::<_,i64>(1)?,"mine":r.get::<_,bool>(2)?}))
    })?.collect::<Result<Vec<_>, _>>()?;
    message["reactions"] = json!(rows);
    message["pinned"] = json!(c.query_row(
        "SELECT EXISTS(SELECT 1 FROM message_pins WHERE message=?1)",
        [id],
        |r| r.get::<_, bool>(0),
    )?);
    if let Some(metadata) = chat_image::metadata(c, id)? {
        message["image"] = metadata;
    }
    Ok(message)
}

pub(super) fn pins(c: &Connection, room: i64, user: i64) -> ApiResult<Value> {
    let mut q = c.prepare(
        "SELECT m.id,m.user,u.name,m.text,m.created FROM message_pins p
         JOIN messages m ON m.id=p.message JOIN users u ON u.id=m.user
         WHERE m.space=?1 ORDER BY p.pinned_at DESC,m.id DESC LIMIT 30",
    )?;
    let rows = q
        .query_map([room], message_row)?
        .collect::<Result<Vec<_>, _>>()?;
    let rows = rows
        .into_iter()
        .map(|message| decorate(c, user, message))
        .collect::<ApiResult<Vec<_>>>()?;
    Ok(json!(rows))
}

/// A single, room-scoped summary for the ordinary history poll. Read only a
/// bounded UTF-8 prefix, not every full pinned message or any attachment blob.
/// Four bytes per Unicode scalar suffice for the first 96, including NUL.
pub(super) fn pin_summary(c: &Connection, room: i64) -> ApiResult<Value> {
    let mut q = c.prepare(
        "SELECT m.id,substr(CAST(m.text AS BLOB),1,384),
                EXISTS(SELECT 1 FROM message_images i WHERE i.message=m.id)
         FROM message_pins p JOIN messages m ON m.id=p.message
         WHERE m.space=?1 ORDER BY p.pinned_at DESC,m.id DESC LIMIT 30",
    )?;
    let rows = q
        .query_map([room], |r| {
            // SQLite can report a zero-length BLOB slice as NULL in the
            // bundled library; an image-only message has an empty caption.
            let prefix: Vec<u8> = r.get::<_, Option<Vec<u8>>>(1)?.unwrap_or_default();
            let preview: String = String::from_utf8_lossy(&prefix).chars().take(96).collect();
            Ok(json!({"id":r.get::<_,i64>(0)?,"preview":preview,"has_image":r.get::<_,bool>(2)?}))
        })?
        .collect::<Result<Vec<_>, _>>()?;
    Ok(json!(rows))
}

/// Only an exact, currently pinned anchor permits opening historical context.
/// Both range scans use the existing (space,id) index, without OFFSET; no
/// generic history paging or access to a different room is introduced.
pub(super) fn pinned_context(c: &Connection, room: i64, user: i64, id: &str) -> ApiResult<Value> {
    let id = id
        .parse::<i64>()
        .ok()
        .filter(|id| *id > 0)
        .ok_or_else(|| bad("invalid message id"))?;
    let anchor = c
        .query_row(
            "SELECT m.id,m.user,u.name,m.text,m.created FROM message_pins p
         JOIN messages m ON m.id=p.message JOIN users u ON u.id=m.user
         WHERE m.space=?1 AND m.id=?2",
            params![room, id],
            message_row,
        )
        .optional()?
        .ok_or(ApiError(StatusCode::NOT_FOUND, "message not found"))?;
    let mut rows = {
        let mut q = c.prepare(
            "SELECT m.id,m.user,u.name,m.text,m.created FROM
             (SELECT * FROM messages WHERE space=?1 AND id<?2 ORDER BY id DESC LIMIT 20) m
             JOIN users u ON u.id=m.user ORDER BY m.id",
        )?;
        let rows = q
            .query_map(params![room, id], message_row)?
            .collect::<Result<Vec<_>, _>>()?;
        rows
    };
    rows.push(anchor);
    let mut q = c.prepare(
        "SELECT m.id,m.user,u.name,m.text,m.created FROM
         (SELECT * FROM messages WHERE space=?1 AND id>?2 ORDER BY id ASC LIMIT 20) m
         JOIN users u ON u.id=m.user ORDER BY m.id",
    )?;
    rows.extend(
        q.query_map(params![room, id], message_row)?
            .collect::<Result<Vec<_>, _>>()?,
    );
    let messages = rows
        .into_iter()
        .map(|message| decorate(c, user, message))
        .collect::<ApiResult<Vec<_>>>()?;
    Ok(json!({"anchor_id":id,"messages":messages}))
}

fn checked_message(c: &Connection, room: i64, id: &str) -> ApiResult<i64> {
    let id = id.parse::<i64>().map_err(|_| bad("invalid message id"))?;
    c.query_row(
        "SELECT id FROM messages WHERE id=?1 AND space=?2",
        params![id, room],
        |r| r.get(0),
    )
    .optional()?
    .ok_or(ApiError(StatusCode::NOT_FOUND, "message not found"))
}

pub(super) fn reaction(
    c: &Connection,
    room: i64,
    user: i64,
    id: &str,
    body: &Value,
) -> ApiResult<Value> {
    let id = checked_message(c, room, id)?;
    let emoji = body["emoji"]
        .as_str()
        .filter(|emoji| EMOJI.contains(emoji))
        .ok_or_else(|| bad("unsupported reaction"))?;
    let selected = body["selected"]
        .as_bool()
        .ok_or_else(|| bad("invalid reaction state"))?;
    if selected {
        c.execute(
            "INSERT OR IGNORE INTO message_reactions(message,user,emoji) VALUES(?1,?2,?3)",
            params![id, user, emoji],
        )?;
    } else {
        c.execute(
            "DELETE FROM message_reactions WHERE message=?1 AND user=?2 AND emoji=?3",
            params![id, user, emoji],
        )?;
    }
    decorate(c, user, message(c, id)?)
}

pub(super) fn pin(
    c: &Connection,
    room: i64,
    user: i64,
    id: &str,
    body: &Value,
    t: i64,
) -> ApiResult<Value> {
    let id = checked_message(c, room, id)?;
    // Direct conversations have no group owner; do not infer a management grant.
    if dm_pair(c, room)?.is_some() {
        return Err(forbidden());
    }
    let group = channel(c, room)?.map_or(room, |(parent, _)| parent);
    let owner = c.query_row("SELECT owner FROM spaces WHERE id=?1", [group], |r| {
        r.get::<_, i64>(0)
    })?;
    if owner != user {
        return Err(forbidden());
    }
    let pinned = body["pinned"]
        .as_bool()
        .ok_or_else(|| bad("invalid pin state"))?;
    if pinned {
        let exists = c.query_row(
            "SELECT EXISTS(SELECT 1 FROM message_pins WHERE message=?1)",
            [id],
            |r| r.get::<_, bool>(0),
        )?;
        let count = c.query_row(
            "SELECT COUNT(*) FROM message_pins p JOIN messages m ON m.id=p.message WHERE m.space=?1",
            [room],|r|r.get::<_,i64>(0))?;
        if !exists && count >= MAX_PINS {
            return Err(ApiError(StatusCode::TOO_MANY_REQUESTS, "pin limit reached"));
        }
        c.execute(
            "INSERT OR IGNORE INTO message_pins(message,pinned_at) VALUES(?1,?2)",
            params![id, t],
        )?;
    } else {
        c.execute("DELETE FROM message_pins WHERE message=?1", [id])?;
    }
    decorate(c, user, message(c, id)?)
}
