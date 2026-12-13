from datetime import date

import psycopg
import pytest

from vinterpas import db, migrate, tours
from vinterpas.config import Settings

SPEC_TABLES = {
    "tour",
    "tour_week",
    "tour_enrollment",
    "feedback",
    "route_port",
    "crew",
    "family",
    "guardian",
    "participant",
    "child_device",
    "pairing_code",
    "picture_code",
    "family_link_invite",
    "session_log",
    "session_participant",
    "sailor_week",
    "family_week",
    "crew_week",
    "club_progress",
    "badge_award",
    "push_subscription",
    "notification_log",
    "invitation",
    "trainer_crew",
    "audit_event",
    # contract section 3
    "app_session",
    "app_setting",
    "family_flag",
    "week_text",
    "login_attempt",
}


def test_all_tables_exist(test_db_url):
    with db.connect(test_db_url) as c:
        have = {r["tablename"] for r in db.all(c, "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    assert SPEC_TABLES <= have
    assert "schema_migrations" in have


def test_migrate_is_idempotent(test_db_url):
    assert migrate.migrate(test_db_url, Settings.from_env().migrations_dir) == []


@pytest.mark.parametrize("table", ["sailor_week", "family_week", "crew_week"])
def test_week_tables_keyed_on_tour_week(test_db_url, table):
    with db.connect(test_db_url) as c:
        cols = db.value(
            c,
            "SELECT string_agg(a.attname, ',' ORDER BY array_position(i.indkey, a.attnum)) FROM pg_index i "
            "JOIN pg_attribute a ON a.attrelid = i.indrelid AND a.attnum = ANY(i.indkey) "
            "WHERE i.indrelid = %s::regclass AND i.indisprimary",
            (table,),
        )
    assert cols.endswith("tour_id,week_seq")


def test_overlapping_tours_rejected(seeded):
    with db.connect(seeded) as c:
        with pytest.raises(psycopg.errors.ExclusionViolation):
            tours.create_tour(
                c,
                key="overlap",
                name_da="X",
                name_en="X",
                start_date=date(2027, 1, 1),
                end_date=date(2027, 1, 12),
                joker_policy="per_tour",
                route_total_nm=10,
            )


def test_seeded_tour_weeks(seeded):
    with db.connect(seeded) as c:
        ven = db.one(c, "SELECT id FROM tour WHERE key = 'ven-rundt'")
        weeks = tours.tour_weeks(c, ven["id"])
        assert [w["label_da"] for w in weeks] == ["Uge 51", "Uge 52", "Uge 53 + 1"]
        sj = db.one(c, "SELECT * FROM tour WHERE key = 'sjaelland-rundt'")
        assert sj["crew_competition_from_week"] == 2
        assert sj["restart_week_seqs"] == [6]
        assert db.value(c, "SELECT count(*) FROM tour_week WHERE tour_id = %s", (sj["id"],)) == 11
        assert db.value(c, "SELECT count(*) FROM route_port WHERE tour_id = %s", (sj["id"],)) == 10
        assert float(db.value(c, "SELECT max(cumulative_nm) FROM route_port WHERE tour_id = %s", (sj["id"],))) == 390.0


def test_child_account_needs_consent(seeded):
    with db.connect(seeded) as c:
        fam = db.value(c, "SELECT id FROM family LIMIT 1")
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO participant (family_id, kind, account_type, nickname, avatar_key) "
                "VALUES (%s, 'sailor', 'child', 'Bo', 'seal')",
                (fam,),
            )


def test_family_delete_cascades(seeded):
    from vinterpas import seed

    with db.connect(seeded) as c:
        c.execute("DELETE FROM family WHERE id = %s", (seed.F_BERG,))
        for table, col in (("participant", "family_id"), ("session_log", "family_id"), ("guardian", "family_id")):
            assert db.value(c, f"SELECT count(*) FROM {table} WHERE {col} = %s", (seed.F_BERG,)) == 0
        assert db.value(c, "SELECT count(*) FROM child_device WHERE participant_id = %s", (seed.P_NOAH,)) == 0
        c.rollback()
