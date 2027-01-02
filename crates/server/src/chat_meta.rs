//! Room-scoped message metadata. Caller has authenticated and checked membership.
use super::*;

const EMOJI: &[&str] = &["👍", "❤️", "😂", "🎉", "😮"];
const MAX_PINS: i64 = 30;
// CROSS JOIN keeps the bounded room index as the outer loop, even on an
// empty/new SQLite statistics database. Every row still checks the exact
// message room and active original pin before exposing metadata.
const PIN_LIST_SQL: &str = "SELECT m.id,m.user,u.name,m.text,m.created
     FROM room_message_pins rp INDEXED BY room_message_pins_order
     CROSS JOIN messages m ON m.id=rp.message AND m.space=rp.room
     CROSS JOIN message_pins p ON p.message=rp.message AND p.pinned_at=rp.pinned_at
     CROSS JOIN users u ON u.id=m.user
     WHERE rp.room=?1 ORDER BY rp.pinned_at DESC,rp.message DESC LIMIT 30";
const PIN_SUMMARY_SQL: &str = "SELECT m.id,substr(CAST(m.text AS BLOB),1,384),
            EXISTS(SELECT 1 FROM message_images i WHERE i.message=m.id)
     FROM room_message_pins rp INDEXED BY room_message_pins_order
     CROSS JOIN messages m ON m.id=rp.message AND m.space=rp.room
     CROSS JOIN message_pins p ON p.message=rp.message AND p.pinned_at=rp.pinned_at
     WHERE rp.room=?1 ORDER BY rp.pinned_at DESC,rp.message DESC LIMIT 30";
const PIN_COUNT_SQL: &str =
    "SELECT COUNT(*) FROM room_message_pins INDEXED BY room_message_pins_order WHERE room=?1";

pub(super) fn schema(c: &Connection) -> rusqlite::Result<()> {
    // All DDL, triggers and the one-time sparse backfill commit together.
    // Keep message_pins exactly two columns; even older INSERT ... VALUES
    // writers remain compatible and populate the new room index via triggers.
    let tx = c.unchecked_transaction()?;
    tx.execute_batch(
        "CREATE TABLE IF NOT EXISTS message_reactions(
            message INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
            user INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            emoji TEXT NOT NULL, PRIMARY KEY(message,user,emoji));
         CREATE TABLE IF NOT EXISTS message_pins(
            message INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
            pinned_at INTEGER NOT NULL);",
    )?;
    let already_migrated: bool = tx.query_row(
        "SELECT EXISTS(SELECT 1 FROM sqlite_schema WHERE type='table' AND name='room_message_pins')",
        [], |r|r.get(0),
    )?;
    tx.execute_batch(
        "CREATE TABLE IF NOT EXISTS room_message_pins(
            room INTEGER NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
            message INTEGER PRIMARY KEY REFERENCES message_pins(message) ON DELETE CASCADE,
            pinned_at INTEGER NOT NULL);
         CREATE INDEX IF NOT EXISTS room_message_pins_order
            ON room_message_pins(room,pinned_at DESC,message DESC);
         CREATE TRIGGER IF NOT EXISTS room_message_pin_insert AFTER INSERT ON message_pins
         BEGIN
            INSERT INTO room_message_pins(room,message,pinned_at)
                SELECT m.space,NEW.message,NEW.pinned_at FROM messages m
                JOIN spaces s ON s.id=m.space WHERE m.id=NEW.message
                ON CONFLICT(message) DO UPDATE SET room=excluded.room,pinned_at=excluded.pinned_at;
         END;
         CREATE TRIGGER IF NOT EXISTS room_message_pin_delete AFTER DELETE ON message_pins
         BEGIN
            DELETE FROM room_message_pins WHERE message=OLD.message;
         END;
         CREATE TRIGGER IF NOT EXISTS room_message_pin_update AFTER UPDATE ON message_pins
         BEGIN
            DELETE FROM room_message_pins WHERE message=OLD.message;
            INSERT INTO room_message_pins(room,message,pinned_at)
                SELECT m.space,NEW.message,NEW.pinned_at FROM messages m
                JOIN spaces s ON s.id=m.space WHERE m.id=NEW.message
                ON CONFLICT(message) DO UPDATE SET room=excluded.room,pinned_at=excluded.pinned_at;
         END;
         CREATE TRIGGER IF NOT EXISTS room_message_pin_move AFTER UPDATE OF space ON messages
         WHEN OLD.space IS NOT NEW.space
         BEGIN
            DELETE FROM room_message_pins WHERE message=OLD.id;
            INSERT INTO room_message_pins(room,message,pinned_at)
                SELECT NEW.space,p.message,p.pinned_at FROM message_pins p
                JOIN spaces s ON s.id=NEW.space WHERE p.message=NEW.id
                ON CONFLICT(message) DO UPDATE SET room=excluded.room,pinned_at=excluded.pinned_at;
         END;",
    )?;
    if !already_migrated {
        // Old databases are read once by sparse pin rows, not their complete
        // message history. Primary-key lookups preserve exact pin timestamps.
        tx.execute_batch(
            "INSERT INTO room_message_pins(room,message,pinned_at)
             SELECT m.space,p.message,p.pinned_at FROM message_pins p
             CROSS JOIN messages m ON m.id=p.message
             CROSS JOIN spaces s ON s.id=m.space;",
        )?;
    }
    tx.commit()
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
    let mut q = c.prepare(PIN_LIST_SQL)?;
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
    let mut q = c.prepare(PIN_SUMMARY_SQL)?;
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
    let mut earlier = c.prepare(
        "SELECT m.id,m.user,u.name,m.text,m.created FROM
         (SELECT * FROM messages WHERE space=?1 AND id<?2 ORDER BY id DESC LIMIT 20) m
         JOIN users u ON u.id=m.user ORDER BY m.id",
    )?;
    let mut rows = earlier
        .query_map(params![room, id], message_row)?
        .collect::<Result<Vec<_>, _>>()?;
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
        let count = c.query_row(PIN_COUNT_SQL, [room], |r| r.get::<_, i64>(0))?;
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

#[cfg(test)]
mod tests {
    use super::*;
    use rusqlite::StatementStatus;

    fn legacy(c: Connection) -> Connection {
        c.execute_batch(
            "PRAGMA foreign_keys=ON;
             CREATE TABLE users(id INTEGER PRIMARY KEY,name TEXT NOT NULL);
             CREATE TABLE spaces(id INTEGER PRIMARY KEY,owner INTEGER REFERENCES users(id));
             CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT,space INTEGER REFERENCES spaces(id),
                user INTEGER REFERENCES users(id),text TEXT NOT NULL,created INTEGER NOT NULL);
             CREATE INDEX messages_space ON messages(space,id);
             CREATE TABLE message_images(message INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE);
             CREATE TABLE message_pins(message INTEGER PRIMARY KEY REFERENCES messages(id) ON DELETE CASCADE,
                pinned_at INTEGER NOT NULL);
             INSERT INTO users VALUES(1,'Fixture owner'); INSERT INTO spaces VALUES(1,1),(2,1);
             WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<30)
             INSERT INTO messages(space,user,text,created) SELECT 1,1,'fixture',i FROM n;
             INSERT INTO message_pins VALUES(1,10),(2,20),(3,30),(4,40),(5,50),(6,60);",
        ).unwrap();
        c
    }
    fn measured(c: &Connection, sql: &str, room: i64) -> (Vec<i64>, i32) {
        let mut q = c.prepare(sql).unwrap();
        let rows = q
            .query_map([room], |r| r.get::<_, i64>(0))
            .unwrap()
            .collect::<Result<Vec<_>, _>>()
            .unwrap();
        (rows, q.get_status(StatementStatus::VmStep))
    }

    #[test]
    fn legacy_positional_writes_and_cascades_keep_room_index_exact() {
        let root = std::env::temp_dir().join(format!(
            "rh-room-pins-{}-{}",
            std::process::id(),
            std::time::SystemTime::now()
                .duration_since(std::time::UNIX_EPOCH)
                .unwrap()
                .as_nanos()
        ));
        std::fs::create_dir(&root).unwrap();
        struct Cleanup(std::path::PathBuf);
        impl Drop for Cleanup {
            fn drop(&mut self) {
                let _ = std::fs::remove_dir_all(&self.0);
            }
        }
        let _cleanup = Cleanup(root.clone());
        let database = root.join("legacy.sqlite");
        let c = legacy(Connection::open(&database).unwrap());
        let original: Vec<(i64, i64)> = {
            let mut q = c
                .prepare("SELECT message,pinned_at FROM message_pins ORDER BY message")
                .unwrap();
            let rows = q
                .query_map([], |r| Ok((r.get(0)?, r.get(1)?)))
                .unwrap()
                .collect::<Result<_, _>>()
                .unwrap();
            rows
        };
        schema(&c).unwrap();
        drop(c);
        // Reopening proves the persisted migration and a distinct old-style
        // connection (which never calls current schema) still writes the two
        // original columns and updates the upgraded reader immediately.
        let c = Connection::open(&database).unwrap();
        c.execute_batch("PRAGMA foreign_keys=ON").unwrap();
        schema(&c).unwrap();
        let writer = Connection::open(&database).unwrap();
        writer.execute_batch("PRAGMA foreign_keys=ON").unwrap();
        assert_eq!(measured(&c, PIN_SUMMARY_SQL, 1).0, vec![6, 5, 4, 3, 2, 1]);
        assert_eq!(
            c.query_row(
                "SELECT COUNT(*) FROM pragma_table_info('message_pins')",
                [],
                |r| r.get::<_, i64>(0)
            )
            .unwrap(),
            2
        );
        let migrated: Vec<(i64, i64)> = {
            let mut q = c
                .prepare("SELECT message,pinned_at FROM message_pins ORDER BY message")
                .unwrap();
            let rows = q
                .query_map([], |r| Ok((r.get(0)?, r.get(1)?)))
                .unwrap()
                .collect::<Result<_, _>>()
                .unwrap();
            rows
        };
        assert_eq!(migrated, original);
        assert_eq!(
            c.query_row("SELECT owner FROM spaces WHERE id=1", [], |r| r
                .get::<_, i64>(0))
                .unwrap(),
            1
        );
        writer
            .execute_batch(
                "INSERT INTO message_pins VALUES(7,60);
                          INSERT OR IGNORE INTO message_pins VALUES(7,999);",
            )
            .unwrap();
        assert_eq!(
            measured(&c, PIN_SUMMARY_SQL, 1).0,
            vec![7, 6, 5, 4, 3, 2, 1]
        );
        writer
            .execute("UPDATE message_pins SET pinned_at=5 WHERE message=7", [])
            .unwrap();
        assert_eq!(
            measured(&c, PIN_SUMMARY_SQL, 1).0,
            vec![6, 5, 4, 3, 2, 1, 7]
        );
        writer
            .execute("UPDATE messages SET space=2 WHERE id=7", [])
            .unwrap();
        assert_eq!(measured(&c, PIN_SUMMARY_SQL, 1).0, vec![6, 5, 4, 3, 2, 1]);
        assert_eq!(measured(&c, PIN_SUMMARY_SQL, 2).0, vec![7]);
        writer
            .execute("DELETE FROM message_pins WHERE message=7", [])
            .unwrap();
        assert!(measured(&c, PIN_SUMMARY_SQL, 2).0.is_empty());
        writer
            .execute("DELETE FROM messages WHERE id=6", [])
            .unwrap();
        assert_eq!(measured(&c, PIN_LIST_SQL, 1).0, vec![5, 4, 3, 2, 1]);
        assert_eq!(measured(&c, PIN_COUNT_SQL, 1).0, vec![5]);
        schema(&c).unwrap();
        assert_eq!(measured(&c, PIN_COUNT_SQL, 1).0, vec![5]);
        assert_eq!(
            c.query_row("SELECT COUNT(*) FROM pragma_foreign_key_check", [], |r| r
                .get::<_, i64>(
                0
            ))
            .unwrap(),
            0
        );
    }

    #[test]
    fn pin_queries_remain_sparse_on_fresh_unanalyzed_sqlite_after_legacy_migration() {
        let c = legacy(Connection::open_in_memory().unwrap());
        schema(&c).unwrap();
        let sqls = [PIN_SUMMARY_SQL, PIN_LIST_SQL, PIN_COUNT_SQL];
        let before: Vec<_> = sqls.iter().map(|sql| measured(&c, sql, 1)).collect();
        c.execute_batch(
            "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<100000)
             INSERT INTO messages(space,user,text,created) SELECT 1,1,'old history',i FROM n;
             WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<100000)
             INSERT INTO messages(space,user,text,created) SELECT 2,1,'other history',i FROM n;
             WITH RECURSIVE n(i) AS (SELECT 3 UNION ALL SELECT i+1 FROM n WHERE i<302)
             INSERT INTO spaces(id,owner) SELECT i,1 FROM n;
             WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM n WHERE i<30)
             INSERT INTO messages(space,user,text,created)
               SELECT s.id,1,'other pinned',n.i FROM spaces s CROSS JOIN n WHERE s.id>=3;
             INSERT INTO message_pins SELECT id,created FROM messages WHERE space>=3;",
        )
        .unwrap();
        // No ANALYZE. Both massive histories and 9,000 unrelated pins must be irrelevant.
        for (i, sql) in sqls.iter().enumerate() {
            let after = measured(&c, sql, 1);
            println!(
                "PIN_QUERY_VM_STEPS index={i} small={} large={}",
                before[i].1, after.1
            );
            assert_eq!(before[i].0, after.0);
            assert!(
                after.1 <= before[i].1 * 2 + 100 && after.1 < 1000,
                "query scales with unrelated history or pins: {}",
                after.1
            );
        }
        assert_eq!(before[0].0, vec![6, 5, 4, 3, 2, 1]);
        assert_eq!(before[1].0, before[0].0);
        assert_eq!(before[2].0, vec![6]);
    }
}
