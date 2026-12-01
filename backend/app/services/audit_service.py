from app.models.audit_log import AuditLog


def audit(db, user_id, action, resource_type, resource_id=None):
    """IDs and action names only; never record clinical text or credentials."""
    db.add(AuditLog(user_id=user_id, action=action, resource_type=resource_type,
                    resource_id=str(resource_id) if resource_id else None))


def audit_read(db, user_id, action, resource_type, resource_id=None):
    audit(db, user_id, action, resource_type, resource_id)
    db.commit()
