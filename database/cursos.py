from __future__ import annotations

from database.conexao import Database
from utils.time import now_iso


async def start_course(
    db: Database,
    *,
    student_discord_id: int,
    instructor_discord_id: int,
    course_name: str,
) -> int:
    await db.execute(
        """
        INSERT INTO course_instances(student_discord_id, instructor_discord_id, course_name, status, started_at)
        VALUES(?, ?, ?, 'INICIADO', ?);
        """,
        (student_discord_id, instructor_discord_id, course_name, now_iso()),
    )
    row = await db.fetchone("SELECT last_insert_rowid() AS id;")
    return int(row["id"]) if row else 0


async def get_course_instance(db: Database, course_id: int) -> dict | None:
    row = await db.fetchone("SELECT * FROM course_instances WHERE id = ?;", (course_id,))
    return dict(row) if row else None


async def finish_course(db: Database, course_id: int, status: str) -> None:
    await db.execute(
        "UPDATE course_instances SET status = ?, finished_at = ? WHERE id = ?;",
        (status, now_iso(), course_id),
    )


async def list_student_courses(db: Database, student_discord_id: int) -> list[dict]:
    rows = await db.fetchall(
        "SELECT * FROM course_instances WHERE student_discord_id = ? ORDER BY id DESC;",
        (student_discord_id,),
    )
    return [dict(r) for r in rows]


async def ranking_instructors(db: Database, *, month_prefix: str | None = None) -> list[dict]:
    where = ""
    params: tuple = ()
    if month_prefix:
        where = "WHERE finished_at LIKE ? AND status = 'APROVADO'"
        params = (f"{month_prefix}%",)
    else:
        where = "WHERE status = 'APROVADO'"

    rows = await db.fetchall(
        f"""
        SELECT instructor_discord_id AS instructor_id, COUNT(*) AS total
        FROM course_instances
        {where}
        GROUP BY instructor_discord_id
        ORDER BY total DESC;
        """,
        params,
    )
    return [dict(r) for r in rows]


async def course_count(db: Database, course_name: str) -> int:
    row = await db.fetchone("SELECT COUNT(*) AS total FROM course_instances WHERE course_name = ?;", (course_name,))
    return int(row["total"]) if row else 0

