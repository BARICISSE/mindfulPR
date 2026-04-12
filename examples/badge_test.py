# Badge visualization test file
# Functions spanning all risk bands for visual validation


def clean_utility(items):
    """LOW: Simple filter. Should get all-green badges."""
    return [i for i in items if i is not None]


def moderate_handler(request, db, cache):
    """MEDIUM: Moderate branching and variables."""
    result = []
    errors = []
    status = "ok"
    for item in request.items:
        if item.valid:
            cached = cache.get(item.id)
            if cached:
                result.append(cached)
            else:
                data = db.fetch(item.id)
                if data:
                    cache.set(item.id, data)
                    result.append(data)
                else:
                    errors.append(f"not found: {item.id}")
        else:
            errors.append(f"invalid: {item.id}")
    if errors:
        status = "partial"
    return result, errors, status


def nightmare_function(req, res, db, cache, auth, logger, config, metrics):
    """HIGH: Deeply nested, many variables, high branching. Should get all-red badges."""
    user = None
    token = None
    result = {}
    errors = []
    warnings = []
    status_code = 200
    audit_log = []
    retry_count = 0
    correlation_id = req.get("id", "none")

    if auth.enabled:
        token = req.headers.get("Authorization")
        if token:
            try:
                user = auth.validate(token)
                if user.suspended:
                    logger.warn(f"Suspended user attempt: {user.id}")
                    return {"error": "suspended"}, 403
                if user.requires_mfa:
                    mfa_token = req.headers.get("X-MFA")
                    if not mfa_token:
                        return {"error": "MFA required"}, 401
                    if not auth.verify_mfa(user, mfa_token):
                        return {"error": "MFA invalid"}, 401
            except Exception as e:
                logger.error(f"Auth error: {e}")
                return {"error": "auth failed"}, 401

    cache_key = f"{req.method}:{req.path}"
    if cache.exists(cache_key):
        cached = cache.get(cache_key)
        if cached and req.method == "GET":
            metrics.record("cache_hit")
            return cached, 200

    try:
        if req.method == "GET":
            if req.path.startswith("/users"):
                if user and user.role == "admin":
                    data = db.query("SELECT * FROM users")
                    for record in data:
                        if record.get("sensitive"):
                            if config.redact_sensitive:
                                record["email"] = "***"
                                record["phone"] = "***"
                                audit_log.append(f"redacted {record['id']}")
                    result["users"] = data
                else:
                    result["users"] = db.query("SELECT id, name FROM users")
            elif req.path.startswith("/reports"):
                if not user:
                    return {"error": "login required"}, 401
                reports = db.query("SELECT * FROM reports WHERE owner = ?", user.id)
                for report in reports:
                    if report.get("draft"):
                        warnings.append(f"Draft report: {report['id']}")
                result["reports"] = reports
        elif req.method == "POST":
            body = req.json()
            if not body:
                return {"error": "empty body"}, 400
            for field in config.required_fields:
                if field not in body:
                    errors.append(f"missing: {field}")
            if errors:
                return {"errors": errors}, 400
            created = db.insert(req.path.strip("/"), body)
            result["created"] = created
            status_code = 201
            metrics.record("write")
    except Exception as e:
        logger.error(f"[{correlation_id}] Failed: {e}")
        metrics.record("error")
        return {"error": "internal"}, 500

    if warnings:
        result["warnings"] = warnings
    if audit_log:
        result["audit"] = audit_log
    cache.set(cache_key, result, ttl=config.cache_ttl)
    return result, status_code
