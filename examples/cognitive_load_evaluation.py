"""
MindfulPR Cognitive Load Evaluation Cases

Each function in this file isolates a specific cognitive load pattern to test
whether MindfulPR correctly identifies which code structures impose the most
mental effort on reviewers.

Test Case 1: High variable density, low nesting
Test Case 2: Deep nesting, moderate variables
Test Case 3: Long but flat (many lines, no nesting)
Test Case 4: Short but deeply nested
Test Case 5: Before-refactor version of a request handler
Test Case 6: After-refactor version of the same handler
"""


# --- Test Case 1: Variable Overload ---
# Many variables in scope but minimal nesting.
# Expected: HIGH score driven primarily by variable count.
# Cognitive prediction: Working memory saturated by tracking too many names.

def build_user_profile(user, preferences, history, notifications, permissions,
                       analytics, cache, feature_flags):
    display_name = user.first_name + " " + user.last_name
    avatar_url = user.avatar or "/default.png"
    email_verified = user.email_verified
    account_age = (today() - user.created_at).days
    tier = permissions.get_tier(user.id)
    unread_count = notifications.count_unread(user.id)
    last_login = history.last_login(user.id)
    session_count = analytics.session_count(user.id, days=30)
    preferred_language = preferences.get("language", "en")
    theme = preferences.get("theme", "light")
    beta_enabled = feature_flags.is_enabled("beta", user.id)
    cached_score = cache.get(f"score:{user.id}")
    reputation = cached_score if cached_score else analytics.compute_reputation(user.id)

    return {
        "name": display_name,
        "avatar": avatar_url,
        "verified": email_verified,
        "age_days": account_age,
        "tier": tier,
        "unread": unread_count,
        "last_login": last_login,
        "sessions_30d": session_count,
        "language": preferred_language,
        "theme": theme,
        "beta": beta_enabled,
        "reputation": reputation,
    }


# --- Test Case 2: Nesting Overload ---
# Deep nesting with moderate variable count.
# Expected: HIGH score driven primarily by nesting depth.
# Cognitive prediction: Reviewer must maintain multiple context frames simultaneously.

def apply_discount(cart, rules):
    final_total = 0
    for item in cart.items:
        price = item.price
        for rule in rules:
            if rule.active:
                if rule.applies_to(item.category):
                    if rule.type == "percentage":
                        if rule.min_quantity <= item.quantity:
                            price = price * (1 - rule.value / 100)
                    elif rule.type == "fixed":
                        if price > rule.value:
                            price = price - rule.value
        final_total += price * item.quantity
    return final_total


# --- Test Case 3: Long but Flat ---
# Many lines of code but no nesting and few variables.
# Expected: LOW or MEDIUM score despite high LOC.
# Cognitive prediction: Sequential steps are easy to chunk; length alone
# does not exhaust working memory.

def configure_application(config):
    config.set("app.name", "MindfulPR")
    config.set("app.version", "1.0.0")
    config.set("app.environment", "production")
    config.set("server.host", "0.0.0.0")
    config.set("server.port", 8080)
    config.set("server.workers", 4)
    config.set("server.timeout", 30)
    config.set("server.keep_alive", 120)
    config.set("database.host", "localhost")
    config.set("database.port", 5432)
    config.set("database.name", "mindfulpr")
    config.set("database.pool_size", 10)
    config.set("database.max_overflow", 20)
    config.set("cache.backend", "redis")
    config.set("cache.host", "localhost")
    config.set("cache.port", 6379)
    config.set("cache.ttl", 3600)
    config.set("logging.level", "INFO")
    config.set("logging.format", "json")
    config.set("logging.output", "stdout")
    config.set("auth.provider", "oauth2")
    config.set("auth.token_expiry", 86400)
    config.set("auth.refresh_enabled", True)
    config.set("metrics.enabled", True)
    config.set("metrics.interval", 60)
    config.set("metrics.endpoint", "/metrics")
    config.set("cors.allowed_origins", "*")
    config.set("cors.allowed_methods", "GET,POST,PUT,DELETE")
    config.set("cors.max_age", 600)
    config.set("ratelimit.enabled", True)
    config.set("ratelimit.requests_per_minute", 100)
    config.set("ratelimit.burst", 20)
    config.set("features.dark_mode", True)
    config.set("features.notifications", True)
    config.set("features.analytics", True)
    config.set("features.export", False)
    return config


# --- Test Case 4: Short but Deeply Nested ---
# Few lines of code but extreme nesting.
# Expected: HIGH score despite short function length.
# Cognitive prediction: Each nesting level adds a context frame to working
# memory. A reviewer reading this must track all active conditions at once.

def check_access(user, resource, env):
    if user:
        if user.active:
            if resource.requires_auth:
                if user.role in resource.allowed_roles:
                    if env.region in resource.regions:
                        if not resource.maintenance:
                            return True
    return False


# --- Test Case 5: Before Refactoring ---
# A realistic request handler with mixed high-load patterns.
# Expected: HIGH score from combined variable overload, deep nesting, and branching.

def handle_payment_before(request, payment_service, db, mailer, logger, config):
    result = {}
    errors = []
    receipt = None
    user = request.user
    amount = request.body.get("amount")
    currency = request.body.get("currency", "USD")
    method = request.body.get("method")
    idempotency_key = request.headers.get("Idempotency-Key")

    if not amount or not method:
        return {"error": "missing fields"}, 400

    if idempotency_key:
        existing = db.find("payments", {"idempotency_key": idempotency_key})
        if existing:
            return {"payment": existing}, 200

    if method == "card":
        if not request.body.get("card_token"):
            return {"error": "missing card token"}, 400
        try:
            charge = payment_service.charge_card(
                user_id=user.id,
                amount=amount,
                currency=currency,
                token=request.body["card_token"],
            )
            if charge.status == "failed":
                logger.error(f"Card charge failed: {charge.error}")
                return {"error": charge.error}, 402
            receipt = charge.receipt_id
        except Exception as e:
            logger.error(f"Payment error: {e}")
            return {"error": "payment failed"}, 500
    elif method == "bank_transfer":
        if amount < config.min_bank_transfer:
            return {"error": f"minimum amount is {config.min_bank_transfer}"}, 400
        transfer = payment_service.initiate_transfer(
            user_id=user.id,
            amount=amount,
            currency=currency,
        )
        receipt = transfer.reference_id
    else:
        return {"error": f"unsupported method: {method}"}, 400

    db.insert("payments", {
        "user_id": user.id,
        "amount": amount,
        "currency": currency,
        "method": method,
        "receipt": receipt,
        "idempotency_key": idempotency_key,
    })

    if config.send_receipt_email:
        try:
            mailer.send(user.email, "Payment Receipt", f"Receipt: {receipt}")
        except Exception as e:
            logger.warning(f"Email failed: {e}")

    return {"payment": {"receipt": receipt, "amount": amount, "currency": currency}}, 201


# --- Test Case 6: After Refactoring ---
# Same logic as Case 5, broken into smaller functions.
# Expected: Each function scores LOW or MEDIUM individually.
# Cognitive prediction: Chunking reduces working memory demand.

def handle_payment_after(request, payment_service, db, mailer, logger, config):
    amount = request.body.get("amount")
    currency = request.body.get("currency", "USD")
    method = request.body.get("method")

    if not amount or not method:
        return {"error": "missing fields"}, 400

    existing = _check_idempotency(request, db)
    if existing:
        return {"payment": existing}, 200

    receipt, error = _process_payment(request.user, amount, currency, method,
                                      request.body, payment_service, config, logger)
    if error:
        return error

    _save_payment(db, request.user.id, amount, currency, method, receipt,
                  request.headers.get("Idempotency-Key"))
    _send_receipt(mailer, logger, request.user.email, receipt, config)

    return {"payment": {"receipt": receipt, "amount": amount, "currency": currency}}, 201


def _check_idempotency(request, db):
    key = request.headers.get("Idempotency-Key")
    if key:
        return db.find("payments", {"idempotency_key": key})
    return None


def _process_payment(user, amount, currency, method, body, service, config, logger):
    if method == "card":
        return _charge_card(user, amount, currency, body, service, logger)
    if method == "bank_transfer":
        return _initiate_transfer(user, amount, currency, service, config)
    return None, ({"error": f"unsupported method: {method}"}, 400)


def _charge_card(user, amount, currency, body, service, logger):
    token = body.get("card_token")
    if not token:
        return None, ({"error": "missing card token"}, 400)
    try:
        charge = service.charge_card(user_id=user.id, amount=amount,
                                     currency=currency, token=token)
        if charge.status == "failed":
            return None, ({"error": charge.error}, 402)
        return charge.receipt_id, None
    except Exception as e:
        logger.error(f"Payment error: {e}")
        return None, ({"error": "payment failed"}, 500)


def _initiate_transfer(user, amount, currency, service, config):
    if amount < config.min_bank_transfer:
        return None, ({"error": f"minimum is {config.min_bank_transfer}"}, 400)
    transfer = service.initiate_transfer(user_id=user.id, amount=amount,
                                          currency=currency)
    return transfer.reference_id, None


def _save_payment(db, user_id, amount, currency, method, receipt, idempotency_key):
    db.insert("payments", {
        "user_id": user_id, "amount": amount, "currency": currency,
        "method": method, "receipt": receipt, "idempotency_key": idempotency_key,
    })


def _send_receipt(mailer, logger, email, receipt, config):
    if config.send_receipt_email:
        try:
            mailer.send(email, "Payment Receipt", f"Receipt: {receipt}")
        except Exception as e:
            logger.warning(f"Email failed: {e}")
