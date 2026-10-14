"""add push/download/keyword/tracked tables

Revision ID: b8c1e7a2f9d4
Revises: a4e8f2c91b3d
Create Date: 2026-10-14 03:30:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b8c1e7a2f9d4'
down_revision: Union[str, None] = 'a4e8f2c91b3d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'push_records',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('target_url', sa.String(length=256), nullable=False),
        sa.Column('note_ids', sa.JSON(), nullable=False),
        sa.Column('album_id', sa.String(length=64), nullable=False),
        sa.Column('created', sa.Integer(), nullable=False),
        sa.Column('skipped', sa.Integer(), nullable=False),
        sa.Column('failed', sa.Integer(), nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_push_records_user_id'), 'push_records', ['user_id'], unique=False)
    op.create_index(op.f('ix_push_records_created_at'), 'push_records', ['created_at'], unique=False)

    op.create_table(
        'download_jobs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('note_id', sa.Integer(), nullable=False),
        sa.Column('status', sa.String(length=16), nullable=False),
        sa.Column('total_assets', sa.Integer(), nullable=False),
        sa.Column('downloaded', sa.Integer(), nullable=False),
        sa.Column('failed_count', sa.Integer(), nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.Column('finished_at', sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_download_jobs_user_id'), 'download_jobs', ['user_id'], unique=False)
    op.create_index(op.f('ix_download_jobs_note_id'), 'download_jobs', ['note_id'], unique=False)
    op.create_index(op.f('ix_download_jobs_status'), 'download_jobs', ['status'], unique=False)

    op.create_table(
        'keyword_collect_tasks',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=128), nullable=False),
        sa.Column('platform_account_id', sa.Integer(), nullable=False),
        sa.Column('keywords', sa.JSON(), nullable=False),
        sa.Column('interval_minutes', sa.Integer(), nullable=False),
        sa.Column('max_notes_per_keyword', sa.Integer(), nullable=False),
        sa.Column('fetch_comments', sa.Integer(), nullable=False),
        sa.Column('enabled', sa.Integer(), nullable=False),
        sa.Column('last_run_at', sa.DateTime(), nullable=True),
        sa.Column('last_result', sa.JSON(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.Column('updated_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_keyword_collect_tasks_user_id'), 'keyword_collect_tasks', ['user_id'], unique=False)
    op.create_index(op.f('ix_keyword_collect_tasks_platform_account_id'), 'keyword_collect_tasks', ['platform_account_id'], unique=False)

    op.create_table(
        'keyword_collect_runs',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('task_id', sa.Integer(), nullable=False),
        sa.Column('keyword', sa.String(length=128), nullable=False),
        sa.Column('added', sa.Integer(), nullable=False),
        sa.Column('skipped', sa.Integer(), nullable=False),
        sa.Column('failed', sa.Integer(), nullable=False),
        sa.Column('error', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_keyword_collect_runs_task_id'), 'keyword_collect_runs', ['task_id'], unique=False)
    op.create_index(op.f('ix_keyword_collect_runs_created_at'), 'keyword_collect_runs', ['created_at'], unique=False)

    op.create_table(
        'tracked_users',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('user_id', sa.Integer(), nullable=False),
        sa.Column('author_name', sa.String(length=128), nullable=False),
        sa.Column('note_count', sa.Integer(), nullable=False),
        sa.Column('last_seen_at', sa.DateTime(), nullable=True),
        sa.Column('created_at', sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_tracked_users_user_id'), 'tracked_users', ['user_id'], unique=False)
    op.create_index(op.f('ix_tracked_users_author_name'), 'tracked_users', ['author_name'], unique=False)


def downgrade() -> None:
    op.drop_table('tracked_users')
    op.drop_table('keyword_collect_runs')
    op.drop_table('keyword_collect_tasks')
    op.drop_table('download_jobs')
    op.drop_table('push_records')
