"""Create the original schema or adopt tables previously built by init_db."""

from alembic import op

revision = "b72c983a0124"
down_revision = "ff15daa0b12f"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("""
        CREATE TABLE IF NOT EXISTS audit_logs (
            id SERIAL NOT NULL,
            execution_id VARCHAR(255),
            actor_type VARCHAR(100) NOT NULL,
            actor_id VARCHAR(255),
            action VARCHAR(500) NOT NULL,
            reasoning TEXT,
            source_references JSON,
            result JSON,
            timestamp TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id SERIAL NOT NULL,
            title VARCHAR(500) NOT NULL,
            source_type VARCHAR(100) NOT NULL,
            source_uri TEXT,
            version VARCHAR(100) NOT NULL,
            content_hash VARCHAR(128),
            effective_from TIMESTAMP WITHOUT TIME ZONE,
            effective_until TIMESTAMP WITHOUT TIME ZONE,
            is_active BOOLEAN NOT NULL,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS entities (
            id SERIAL NOT NULL,
            entity_type VARCHAR(100) NOT NULL,
            name VARCHAR(500) NOT NULL,
            external_id VARCHAR(255),
            description TEXT,
            properties JSON,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS skills (
            id SERIAL NOT NULL,
            skill_id VARCHAR(255) NOT NULL,
            name VARCHAR(500) NOT NULL,
            description TEXT,
            version VARCHAR(100) NOT NULL,
            status VARCHAR(50) NOT NULL,
            risk_level VARCHAR(50) NOT NULL,
            definition JSON NOT NULL,
            confidence FLOAT NOT NULL,
            requires_approval BOOLEAN NOT NULL,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            updated_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS document_chunks (
            id SERIAL NOT NULL,
            document_id INTEGER NOT NULL,
            chunk_index INTEGER NOT NULL,
            content TEXT NOT NULL,
            embedding VECTOR(1536),
            metadata_json JSON,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(document_id) REFERENCES documents (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS executions (
            id SERIAL NOT NULL,
            execution_id VARCHAR(255) NOT NULL,
            skill_id INTEGER,
            agent_name VARCHAR(255),
            input_data JSON,
            output_data JSON,
            status VARCHAR(50) NOT NULL,
            error_message TEXT,
            started_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            completed_at TIMESTAMP WITHOUT TIME ZONE,
            PRIMARY KEY (id),
            FOREIGN KEY(skill_id) REFERENCES skills (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS policies (
            id SERIAL NOT NULL,
            name VARCHAR(500) NOT NULL,
            description TEXT,
            version VARCHAR(100) NOT NULL,
            source_document_id INTEGER,
            authority_level INTEGER NOT NULL,
            effective_from TIMESTAMP WITHOUT TIME ZONE,
            effective_until TIMESTAMP WITHOUT TIME ZONE,
            is_active BOOLEAN NOT NULL,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(source_document_id) REFERENCES documents (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS skill_steps (
            id SERIAL NOT NULL,
            skill_id INTEGER NOT NULL,
            step_order INTEGER NOT NULL,
            name VARCHAR(255) NOT NULL,
            action TEXT NOT NULL,
            tool_name VARCHAR(255),
            requires_approval BOOLEAN NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(skill_id) REFERENCES skills (id)
        )
    """)
    op.execute("""
        CREATE TABLE IF NOT EXISTS rules (
            id SERIAL NOT NULL,
            policy_id INTEGER NOT NULL,
            name VARCHAR(500) NOT NULL,
            condition TEXT NOT NULL,
            action TEXT NOT NULL,
            priority INTEGER NOT NULL,
            confidence FLOAT NOT NULL,
            requires_human_validation BOOLEAN NOT NULL,
            source_document_id INTEGER,
            created_at TIMESTAMP WITHOUT TIME ZONE NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(policy_id) REFERENCES policies (id),
            FOREIGN KEY(source_document_id) REFERENCES documents (id)
        )
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_audit_logs_execution_id ON audit_logs (execution_id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_audit_logs_id ON audit_logs (id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_audit_logs_timestamp ON audit_logs (timestamp)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_documents_content_hash ON documents (content_hash)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_documents_id ON documents (id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_entities_entity_type ON entities (entity_type)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_entities_external_id ON entities (external_id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_entities_id ON entities (id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_entities_name ON entities (name)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_skills_id ON skills (id)
    """)
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS ix_skills_skill_id ON skills (skill_id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_document_chunks_document_id ON document_chunks (document_id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_document_chunks_id ON document_chunks (id)
    """)
    op.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS ix_executions_execution_id ON executions (execution_id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_executions_id ON executions (id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_policies_id ON policies (id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_skill_steps_id ON skill_steps (id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_skill_steps_skill_id ON skill_steps (skill_id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_rules_id ON rules (id)
    """)
    op.execute("""
        CREATE INDEX IF NOT EXISTS ix_rules_policy_id ON rules (policy_id)
    """)


def downgrade():
    # Existing installations can own every table in this baseline.
    raise RuntimeError("Baseline downgrade would risk deleting pre-existing company data.")
