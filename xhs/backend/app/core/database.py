from __future__ import annotations

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from backend.app.core.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()

_connect_args = {}
if settings.database_url.startswith("sqlite"):
    _connect_args["check_same_thread"] = False
    _connect_args["timeout"] = 30
    import os
    db_path = settings.database_url.replace("sqlite:///", "")
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)

_pool_kwargs = {}
if settings.database_url.startswith("sqlite"):
    # Concurrent download jobs + cloud poller + API sessions exhaust default QueuePool (5+10).
    _pool_kwargs = {"pool_size": 32, "max_overflow": 64, "pool_timeout": 60, "pool_recycle": 1800}
else:
    _pool_kwargs = {"pool_size": 20, "max_overflow": 40, "pool_timeout": 60, "pool_recycle": 1800}

engine = create_engine(
    settings.database_url,
    connect_args=_connect_args,
    pool_pre_ping=True,
    **_pool_kwargs,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@event.listens_for(engine, "connect")
def _configure_sqlite_connection(dbapi_connection, connection_record) -> None:
    if not settings.database_url.startswith("sqlite"):
        return

    cursor = dbapi_connection.cursor()
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA busy_timeout=15000")
    cursor.execute("PRAGMA synchronous=NORMAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def init_db(bind=engine) -> None:
    import backend.app.models  # noqa: F401

    _run_alembic_migrations()
    _ensure_optional_columns(bind)
    _ensure_wechat_tables(bind)
    _bootstrap_admin(bind)
    _normalize_model_config_names(bind)
    _normalize_sqlite_datetime_storage(bind)


def _run_alembic_migrations() -> None:
    try:
        from alembic import command
        from alembic.config import Config

        import os

        ini_path = os.path.join(os.path.dirname(__file__), "..", "..", "alembic.ini")
        ini_path = os.path.normpath(ini_path)
        if not os.path.exists(ini_path):
            Base.metadata.create_all(bind=engine)
            return

        alembic_cfg = Config(ini_path)
        alembic_cfg.set_main_option("sqlalchemy.url", settings.database_url)

        inspector = inspect(engine)
        has_tables = bool(inspector.get_table_names())
        has_alembic = "alembic_version" in inspector.get_table_names()

        if has_tables and not has_alembic:
            command.stamp(alembic_cfg, "head")
        elif not has_tables:
            import backend.app.models  # noqa: F401

            Base.metadata.create_all(bind=engine)
            command.stamp(alembic_cfg, "head")
        else:
            command.upgrade(alembic_cfg, "head")
    except ImportError:
        Base.metadata.create_all(bind=engine)


def _ensure_wechat_tables(bind) -> None:
    """新模块不接入既有迁移链，启动时补建缺失表。"""
    import backend.app.models  # noqa: F401

    Base.metadata.create_all(bind=bind, checkfirst=True)


def _ensure_optional_columns(bind) -> None:
    """为存量库补列，避免只加模型字段后旧库启动即报错。"""
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())

    if "note_assets" in tables:
        columns = {column["name"] for column in inspector.get_columns("note_assets")}
        if "private_at" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE note_assets ADD COLUMN private_at DATETIME NULL"))
        if "xhs_token" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE note_assets ADD COLUMN xhs_token VARCHAR(80) NOT NULL DEFAULT ''"))
                conn.execute(text("CREATE INDEX IF NOT EXISTS ix_note_assets_xhs_token ON note_assets (xhs_token)"))

    if "telegram_settings" in tables:
        columns = {column["name"] for column in inspector.get_columns("telegram_settings")}
        with bind.begin() as conn:
            if "ingest_enabled" not in columns:
                conn.execute(text("ALTER TABLE telegram_settings ADD COLUMN ingest_enabled BOOLEAN NOT NULL DEFAULT 0"))
            if "ingest_chat_ids" not in columns:
                conn.execute(text("ALTER TABLE telegram_settings ADD COLUMN ingest_chat_ids TEXT NULL"))
            if "ingest_offset" not in columns:
                conn.execute(text("ALTER TABLE telegram_settings ADD COLUMN ingest_offset BIGINT NOT NULL DEFAULT 0"))

    if "wechat_accounts" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_accounts")}
        if "mini_private_key_path" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_accounts ADD COLUMN mini_private_key_path VARCHAR(255) NOT NULL DEFAULT ''"))
        if "follow_qr_url" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_accounts ADD COLUMN follow_qr_url TEXT NULL"))
        if "subscribe_reply" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_accounts ADD COLUMN subscribe_reply TEXT NULL"))
        if "subscribe_image_url" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_accounts ADD COLUMN subscribe_image_url TEXT NULL"))

    if "wechat_keywords" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_keywords")}
        if "reply_image_url" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_keywords ADD COLUMN reply_image_url TEXT NULL"))

    if "wechat_subscribe_templates" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_subscribe_templates")}
        if "is_primary" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_subscribe_templates ADD COLUMN is_primary TINYINT(1) NOT NULL DEFAULT 0"))
        if "source" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_subscribe_templates ADD COLUMN source VARCHAR(16) NOT NULL DEFAULT 'manual'"))

    if "wechat_subscribe_consents" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_subscribe_consents")}
        if "button_key" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_subscribe_consents ADD COLUMN button_key VARCHAR(32) NOT NULL DEFAULT ''"))

    if "wechat_mini_pickup_items" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_pickup_items")}
        additions = (
            ("is_public", "BOOLEAN NOT NULL DEFAULT 1"),
            ("pickup_code", "VARCHAR(64) NOT NULL DEFAULT ''"),
            ("category", "VARCHAR(64) NOT NULL DEFAULT ''"),
            ("valid_hours", "INTEGER NOT NULL DEFAULT 0"),
            ("expires_at", "DATETIME NULL"),
        )
        with bind.begin() as conn:
            for name, ddl in additions:
                if name not in columns:
                    conn.execute(text(f"ALTER TABLE wechat_mini_pickup_items ADD COLUMN {name} {ddl}"))

    if "wechat_mini_pickup_unlocks" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_pickup_unlocks")}
        if "expires_at" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_mini_pickup_unlocks ADD COLUMN expires_at DATETIME NULL"))

    if "wechat_qrcodes" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_qrcodes")}
        if "binding_id" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_qrcodes ADD COLUMN binding_id INTEGER"))

    if "wechat_qrcode_events" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_qrcode_events")}
        with bind.begin() as conn:
            if "uid" not in columns:
                conn.execute(text("ALTER TABLE wechat_qrcode_events ADD COLUMN uid VARCHAR(32) NOT NULL DEFAULT ''"))
            if "subject_hash" not in columns:
                conn.execute(text("ALTER TABLE wechat_qrcode_events ADD COLUMN subject_hash VARCHAR(64) NOT NULL DEFAULT ''"))
        columns = {column["name"] for column in inspector.get_columns("wechat_qrcode_events")}
        with bind.begin() as conn:
            if "uid" in columns:
                try:
                    conn.execute(text("CREATE INDEX ix_wechat_qrcode_events_uid ON wechat_qrcode_events (uid)"))
                except Exception:
                    pass
            if "subject_hash" in columns:
                try:
                    conn.execute(text("CREATE INDEX ix_wechat_qrcode_events_subject_hash ON wechat_qrcode_events (subject_hash)"))
                except Exception:
                    pass

    if "wechat_album_links" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_album_links")}
        with bind.begin() as conn:
            if "code_prev_hash" not in columns:
                conn.execute(text("ALTER TABLE wechat_album_links ADD COLUMN code_prev_hash VARCHAR(64) NOT NULL DEFAULT ''"))
            if "code_prev_expires_at" not in columns:
                conn.execute(text("ALTER TABLE wechat_album_links ADD COLUMN code_prev_expires_at DATETIME NULL"))
            if "qrcode_id" not in columns:
                conn.execute(text("ALTER TABLE wechat_album_links ADD COLUMN qrcode_id INTEGER NULL"))
            if "channel" not in columns:
                conn.execute(text("ALTER TABLE wechat_album_links ADD COLUMN channel VARCHAR(64) NOT NULL DEFAULT ''"))

    if "wechat_mini_user_groups" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_user_groups")}
        with bind.begin() as conn:
            if "privileges" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_user_groups ADD COLUMN privileges JSON NULL"))
            if "default_duration" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_user_groups ADD COLUMN default_duration VARCHAR(16) NOT NULL DEFAULT 'permanent'"))
            if "is_default" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_user_groups ADD COLUMN is_default BOOLEAN NOT NULL DEFAULT 0"))

    if "wechat_mini_users" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_users")}
        if "active_group_id" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_mini_users ADD COLUMN active_group_id INTEGER NULL"))
        if "prev_login_at" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_mini_users ADD COLUMN prev_login_at DATETIME NULL"))

    if "wechat_mini_user_group_members" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_user_group_members")}
        if "expires_at" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_mini_user_group_members ADD COLUMN expires_at DATETIME NULL"))

    if "wechat_mini_point_accounts" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_point_accounts")}
        if "makeup_cards" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_mini_point_accounts ADD COLUMN makeup_cards INTEGER NOT NULL DEFAULT 0"))

    if "wechat_mini_checkins" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_checkins")}
        if "makeup" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_mini_checkins ADD COLUMN makeup BOOLEAN NOT NULL DEFAULT 0"))

    if "wechat_mini_unlocks" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_unlocks")}
        with bind.begin() as conn:
            if "qrcode_id" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_unlocks ADD COLUMN qrcode_id INTEGER NULL"))
            if "channel" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_unlocks ADD COLUMN channel VARCHAR(64) NOT NULL DEFAULT ''"))

    if "wechat_drafts" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_drafts")}
        with bind.begin() as conn:
            if "layout" not in columns:
                conn.execute(text("ALTER TABLE wechat_drafts ADD COLUMN layout VARCHAR(16) NOT NULL DEFAULT ''"))
            if "tracking_id" not in columns:
                conn.execute(text("ALTER TABLE wechat_drafts ADD COLUMN tracking_id VARCHAR(32) NOT NULL DEFAULT ''"))
            if "is_adopted" not in columns:
                conn.execute(text("ALTER TABLE wechat_drafts ADD COLUMN is_adopted BOOLEAN NOT NULL DEFAULT 0"))
            if "sync_status" not in columns:
                conn.execute(text("ALTER TABLE wechat_drafts ADD COLUMN sync_status VARCHAR(16) NOT NULL DEFAULT ''"))

    if "wechat_draft_articles" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_draft_articles")}
        with bind.begin() as conn:
            if "image_urls" not in columns:
                conn.execute(text("ALTER TABLE wechat_draft_articles ADD COLUMN image_urls JSON NULL"))
            if "blocks_json" not in columns:
                conn.execute(text("ALTER TABLE wechat_draft_articles ADD COLUMN blocks_json JSON NULL"))

    if "wechat_album_bindings" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_album_bindings")}
        if "unlock_open_mode" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN unlock_open_mode VARCHAR(16) NOT NULL DEFAULT 'miniapp'"))
        if "searchable" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN searchable TINYINT(1) NOT NULL DEFAULT 1"))
        if "search_visible" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN search_visible TINYINT(1) NOT NULL DEFAULT 1"))
        if "account_scope" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN account_scope VARCHAR(16) NOT NULL DEFAULT 'single'"))
        if "entry_scenes" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN entry_scenes VARCHAR(255) NOT NULL DEFAULT ''"))
        if "access_mode" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN access_mode VARCHAR(16) NOT NULL DEFAULT 'any'"))
        if "clients" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN clients VARCHAR(64) NOT NULL DEFAULT ''"))
        if "miniapp_reply" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN miniapp_reply TINYINT(1) NOT NULL DEFAULT 0"))
        if "reply_thumb_media_id" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN reply_thumb_media_id VARCHAR(128) NOT NULL DEFAULT ''"))
        if "ad_exempt_group_ids" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN ad_exempt_group_ids JSON NULL"))
        if "ad_enabled" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN ad_enabled TINYINT(1) NOT NULL DEFAULT 1"))
        if "code_enabled" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN code_enabled TINYINT(1) NOT NULL DEFAULT 1"))
        if "app_only" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN app_only TINYINT(1) NOT NULL DEFAULT 0"))
        if "photo_api_base" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN photo_api_base VARCHAR(255) NOT NULL DEFAULT ''"))
        if "photo_api_mode" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN photo_api_mode VARCHAR(16) NOT NULL DEFAULT 'off'"))
        if "scene_cutoff_mode" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN scene_cutoff_mode VARCHAR(16) NOT NULL DEFAULT 'off'"))
        if "stale_notice" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_album_bindings ADD COLUMN stale_notice TEXT NULL"))

    if "wechat_mini_pages" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_pages")}
        if "access_mode" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_mini_pages ADD COLUMN access_mode VARCHAR(16) NOT NULL DEFAULT 'public'"))

    if "wechat_mini_uploads" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_uploads")}
        if "thumb" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_mini_uploads ADD COLUMN thumb VARCHAR(512) NOT NULL DEFAULT ''"))

    if "wechat_notifications" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_notifications")}
        if "source" not in columns:
            with bind.begin() as conn:
                conn.execute(text("ALTER TABLE wechat_notifications ADD COLUMN source VARCHAR(16) NOT NULL DEFAULT 'manual'"))

    if "wechat_mini_users" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_users")}
        with bind.begin() as conn:
            if "nickname" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_users ADD COLUMN nickname VARCHAR(64) NOT NULL DEFAULT ''"))
            if "avatar_url" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_users ADD COLUMN avatar_url VARCHAR(512) NOT NULL DEFAULT ''"))
            if "background_url" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_users ADD COLUMN background_url VARCHAR(512) NOT NULL DEFAULT ''"))
            if "is_reviewer" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_users ADD COLUMN is_reviewer TINYINT(1) NOT NULL DEFAULT 0"))
            if "qq" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_users ADD COLUMN qq VARCHAR(32) NULL"))
            if "password_hash" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_users ADD COLUMN password_hash VARCHAR(128) NOT NULL DEFAULT ''"))
        try:
            with bind.begin() as conn:
                conn.execute(text("CREATE UNIQUE INDEX uq_wechat_mini_users_qq ON wechat_mini_users (qq)"))
        except Exception:
            pass

    if "wechat_mini_nonces" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_mini_nonces")}
        with bind.begin() as conn:
            if "clicked_at" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_nonces ADD COLUMN clicked_at DATETIME NULL"))
            if "click_ip_hash" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_nonces ADD COLUMN click_ip_hash VARCHAR(64) NOT NULL DEFAULT ''"))
            if "click_ua_hash" not in columns:
                conn.execute(text("ALTER TABLE wechat_mini_nonces ADD COLUMN click_ua_hash VARCHAR(64) NOT NULL DEFAULT ''"))

    if "wechat_draft_schedules" in tables:
        columns = {column["name"] for column in inspector.get_columns("wechat_draft_schedules")}
        with bind.begin() as conn:
            if "qr_mode" not in columns:
                conn.execute(text("ALTER TABLE wechat_draft_schedules ADD COLUMN qr_mode VARCHAR(16) NOT NULL DEFAULT 'auto'"))
            if "qr_material_id" not in columns:
                conn.execute(text("ALTER TABLE wechat_draft_schedules ADD COLUMN qr_material_id INTEGER NULL"))

    if "yike_sync_items" in tables:
        columns = {column["name"] for column in inspector.get_columns("yike_sync_items")}
        with bind.begin() as conn:
            if "source_url" not in columns:
                conn.execute(text("ALTER TABLE yike_sync_items ADD COLUMN source_url TEXT NULL"))
            if "attempts" not in columns:
                conn.execute(text("ALTER TABLE yike_sync_items ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0"))

    if "keyword_collect_tasks" in tables:
        columns = {column["name"] for column in inspector.get_columns("keyword_collect_tasks")}
        with bind.begin() as conn:
            if "collect_mode" not in columns:
                conn.execute(text("ALTER TABLE keyword_collect_tasks ADD COLUMN collect_mode VARCHAR(16) NOT NULL DEFAULT 'keyword'"))
            if "homefeed_category" not in columns:
                conn.execute(text("ALTER TABLE keyword_collect_tasks ADD COLUMN homefeed_category VARCHAR(64) NOT NULL DEFAULT 'homefeed_recommend'"))


def _bootstrap_admin(bind) -> None:
    """把配置指定的用户提升为总管理员（幂等，便于首次部署）。"""
    username = (get_settings().admin_username or "").strip()
    if not username:
        return
    inspector = inspect(bind)
    if "users" not in set(inspector.get_table_names()):
        return
    with bind.begin() as connection:
        connection.execute(
            text("UPDATE users SET role = 'admin' WHERE username = :username AND role <> 'admin'"),
            {"username": username},
        )
        if "telegram_settings" in set(inspector.get_table_names()):
            admin_id = connection.execute(
                text("SELECT id FROM users WHERE username = :username"),
                {"username": username},
            ).scalar()
            rows = connection.execute(
                text("SELECT id, user_id FROM telegram_settings ORDER BY id")
            ).all()
            if admin_id and len(rows) == 1 and rows[0][1] is None:
                connection.execute(
                    text("UPDATE telegram_settings SET user_id = :user_id WHERE id = :row_id"),
                    {"user_id": admin_id, "row_id": rows[0][0]},
                )


def _normalize_model_config_names(bind) -> None:
    inspector = inspect(bind)
    table_names = set(inspector.get_table_names())
    if "model_configs" not in table_names:
        return

    with bind.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE IF NOT EXISTS app_migrations ("
                "name VARCHAR(128) PRIMARY KEY, applied_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)"
            )
        )
        applied = connection.execute(
            text("SELECT name FROM app_migrations WHERE name = 'normalize_legacy_gpt_54_model_name_v1'")
        ).first()
        if applied:
            return
        connection.execute(text("UPDATE model_configs SET model_name = 'gpt-5.4' WHERE model_name = 'gpt5.4'"))
        connection.execute(text("INSERT INTO app_migrations (name) VALUES ('normalize_legacy_gpt_54_model_name_v1')"))


def _normalize_sqlite_datetime_storage(bind) -> None:
    dialect_name = getattr(getattr(bind, "dialect", None), "name", "")
    if dialect_name != "sqlite":
        return

    datetime_columns = {
        "users": ["created_at"],
        "platform_accounts": ["created_at", "updated_at"],
        "account_cookie_versions": ["created_at"],
        "login_sessions": ["created_at"],
        "notes": ["created_at"],
        "model_configs": ["created_at"],
        "ai_drafts": ["created_at"],
        "ai_generated_assets": ["created_at"],
        "publish_jobs": ["created_at", "published_at"],
        "tasks": ["created_at"],
        "monitoring_targets": ["created_at", "updated_at", "last_refreshed_at"],
        "monitoring_snapshots": ["created_at"],
        "keyword_groups": ["created_at", "updated_at"],
        "api_logs": ["created_at"],
    }
    with bind.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE IF NOT EXISTS app_migrations ("
                "name VARCHAR(128) PRIMARY KEY, applied_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL)"
            )
        )
        applied = connection.execute(
            text("SELECT name FROM app_migrations WHERE name = 'sqlite_datetime_asia_shanghai_v1'")
        ).first()

        inspector = inspect(bind)
        table_names = set(inspector.get_table_names())
        if not applied:
            for table_name, column_names in datetime_columns.items():
                if table_name not in table_names:
                    continue
                existing_columns = {column["name"] for column in inspector.get_columns(table_name)}
                for column_name in column_names:
                    if column_name not in existing_columns:
                        continue
                    connection.execute(
                        text(f"UPDATE {table_name} SET {column_name} = datetime({column_name}, '+8 hours') WHERE {column_name} IS NOT NULL")
                    )
            connection.execute(text("INSERT INTO app_migrations (name) VALUES ('sqlite_datetime_asia_shanghai_v1')"))

        scheduled_at_applied = connection.execute(
            text("SELECT name FROM app_migrations WHERE name = 'sqlite_publish_scheduled_at_asia_shanghai_v1'")
        ).first()
        if scheduled_at_applied:
            return
        if "publish_jobs" in table_names and "scheduled_at" in {column["name"] for column in inspector.get_columns("publish_jobs")}:
            connection.execute(
                text("UPDATE publish_jobs SET scheduled_at = datetime(scheduled_at, '+8 hours') WHERE scheduled_at IS NOT NULL")
            )
        connection.execute(text("INSERT INTO app_migrations (name) VALUES ('sqlite_publish_scheduled_at_asia_shanghai_v1')"))


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
