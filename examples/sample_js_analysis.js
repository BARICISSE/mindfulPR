// Sample JavaScript code for MindfulPR cognitive load testing
// Functions at different cognitive load levels

// LOW: Simple utility
function capitalize(str) {
    return str.charAt(0).toUpperCase() + str.slice(1);
}

// LOW: Array helper
const sum = (arr) => {
    return arr.reduce((a, b) => a + b, 0);
};

// MEDIUM: Form validation with moderate branching
function validateForm(formData, rules, customValidators) {
    const errors = {};
    const warnings = [];
    
    for (const [field, rule] of Object.entries(rules)) {
        const value = formData[field];
        
        if (rule.required && (value === undefined || value === null || value === "")) {
            errors[field] = `${field} is required`;
            continue;
        }
        
        if (rule.minLength && value && value.length < rule.minLength) {
            errors[field] = `${field} must be at least ${rule.minLength} characters`;
        }
        
        if (rule.pattern && value && !rule.pattern.test(value)) {
            errors[field] = `${field} format is invalid`;
        }
        
        if (customValidators && customValidators[field]) {
            const customError = customValidators[field](value, formData);
            if (customError) {
                warnings.push(customError);
            }
        }
    }
    
    return { errors, warnings, isValid: Object.keys(errors).length === 0 };
}

// HIGH: Complex state machine with deep nesting and many variables
function processWebSocketMessage(ws, message, state, handlers, middleware, logger, config) {
    let response = null;
    let newState = { ...state };
    let errors = [];
    let shouldBroadcast = false;
    let broadcastPayload = null;
    let requiresAck = false;
    
    const parsed = JSON.parse(message);
    const messageType = parsed.type;
    const payload = parsed.data;
    const timestamp = parsed.timestamp || Date.now();
    const correlationId = parsed.correlationId || crypto.randomUUID();
    
    for (const mw of middleware) {
        try {
            const result = mw(parsed, state);
            if (result.blocked) {
                logger.warn(`Message blocked by middleware: ${mw.name}`);
                ws.send(JSON.stringify({ type: "error", message: "blocked", correlationId }));
                return;
            }
            if (result.modified) {
                Object.assign(parsed, result.modified);
            }
        } catch (err) {
            logger.error(`Middleware ${mw.name} failed: ${err.message}`);
        }
    }
    
    if (messageType === "auth") {
        if (payload.token) {
            try {
                const user = handlers.auth.verify(payload.token);
                if (user.banned) {
                    ws.close(4003, "Banned");
                    return;
                }
                newState.user = user;
                newState.authenticated = true;
                response = { type: "auth_success", data: { userId: user.id } };
            } catch (e) {
                errors.push("Invalid token");
                response = { type: "auth_failed", data: { reason: e.message } };
            }
        }
    } else if (messageType === "subscribe") {
        if (!state.authenticated) {
            errors.push("Not authenticated");
        } else {
            for (const channel of payload.channels) {
                if (config.allowedChannels.includes(channel)) {
                    if (!newState.subscriptions) {
                        newState.subscriptions = [];
                    }
                    newState.subscriptions.push(channel);
                } else {
                    errors.push(`Channel not allowed: ${channel}`);
                }
            }
            response = { type: "subscribed", data: { channels: newState.subscriptions } };
        }
    } else if (messageType === "message") {
        if (!state.authenticated) {
            errors.push("Not authenticated");
        } else {
            if (payload.target && payload.content) {
                if (payload.content.length > config.maxMessageLength) {
                    errors.push("Message too long");
                } else {
                    shouldBroadcast = true;
                    broadcastPayload = {
                        from: state.user.id,
                        content: payload.content,
                        target: payload.target,
                        timestamp
                    };
                    requiresAck = true;
                }
            }
        }
    }
    
    if (errors.length > 0) {
        response = { type: "error", errors, correlationId };
    }
    
    if (response) {
        response.correlationId = correlationId;
        ws.send(JSON.stringify(response));
    }
    
    if (requiresAck) {
        ws.send(JSON.stringify({ type: "ack", correlationId }));
    }
    
    return { newState, shouldBroadcast, broadcastPayload };
}

module.exports = { capitalize, sum, validateForm, processWebSocketMessage };
