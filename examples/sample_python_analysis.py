# Sample code from open-source patterns for MindfulPR cognitive load testing
# This file contains functions at different cognitive load levels

# LOW: Simple utility
def add(a, b):
    return a + b


# LOW: Basic string formatter
def format_greeting(name, title):
    return f"{title} {name}"


# MEDIUM: Data processing with moderate branching
def parse_user_config(config_dict, defaults, overrides):
    result = {}
    errors = []
    for key, default_value in defaults.items():
        if key in overrides:
            result[key] = overrides[key]
        elif key in config_dict:
            value = config_dict[key]
            if isinstance(value, str) and value.strip() == "":
                result[key] = default_value
                errors.append(f"empty value for {key}")
            else:
                result[key] = value
        else:
            result[key] = default_value
    return result, errors


# HIGH: Complex request handler with deep nesting and many variables
def handle_api_request(request, session, db, cache, rate_limiter, logger, config):
    response_data = {}
    headers = {}
    status_code = 200
    errors = []
    warnings = []
    user = None
    token = request.headers.get("Authorization")
    request_id = request.headers.get("X-Request-ID", "unknown")

    if not rate_limiter.check(request.remote_addr):
        logger.warning(f"Rate limit exceeded for {request.remote_addr}")
        return {"error": "rate limited"}, 429, {}

    if token:
        try:
            user = session.validate_token(token)
            if user.is_disabled:
                return {"error": "account disabled"}, 403, {}
            if user.requires_2fa and not request.headers.get("X-2FA-Token"):
                return {"error": "2FA required"}, 401, {}
        except Exception as e:
            logger.error(f"Auth failed: {e}")
            return {"error": "invalid token"}, 401, {}

    cache_key = f"api:{request.path}:{request.query_string}"
    cached = cache.get(cache_key)
    if cached and not request.headers.get("Cache-Control") == "no-cache":
        return cached, 200, {"X-Cache": "HIT"}

    try:
        if request.method == "GET":
            if request.path.startswith("/users"):
                if user and user.role == "admin":
                    result = db.query("SELECT * FROM users")
                else:
                    result = db.query("SELECT id, name FROM users WHERE active = 1")
                response_data["users"] = result
            elif request.path.startswith("/orders"):
                if not user:
                    return {"error": "auth required"}, 401, {}
                orders = db.query("SELECT * FROM orders WHERE user_id = ?", user.id)
                for order in orders:
                    if order.status == "pending":
                        warnings.append(f"Order {order.id} is still pending")
                response_data["orders"] = orders
        elif request.method == "POST":
            body = request.get_json()
            if not body:
                return {"error": "missing body"}, 400, {}
            for field in config.required_fields:
                if field not in body:
                    errors.append(f"missing field: {field}")
            if errors:
                return {"errors": errors}, 400, {}
            result = db.insert(request.path.strip("/"), body)
            response_data["created"] = result
            status_code = 201
    except Exception as e:
        logger.error(f"Request {request_id} failed: {e}")
        return {"error": "internal error"}, 500, {}

    if warnings:
        response_data["warnings"] = warnings
    cache.set(cache_key, response_data, ttl=config.cache_ttl)
    headers["X-Request-ID"] = request_id
    return response_data, status_code, headers
