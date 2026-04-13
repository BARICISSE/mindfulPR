// Badge visualization test - JavaScript functions at each risk level

function hello(name) {
    return `Hello, ${name}!`;
}

function processFormSubmission(form, validators, sanitizers, db, mailer, logger) {
    const errors = [];
    const cleaned = {};
    let shouldNotify = false;
    let notifyTarget = null;
    let auditTrail = [];

    for (const [field, value] of Object.entries(form)) {
        let sanitized = value;
        if (sanitizers[field]) {
            sanitized = sanitizers[field](value);
        }
        if (validators[field]) {
            for (const rule of validators[field]) {
                if (!rule.test(sanitized)) {
                    if (rule.severity === "error") {
                        errors.push({ field, message: rule.message });
                    } else if (rule.severity === "warning") {
                        auditTrail.push(`warn: ${field} - ${rule.message}`);
                    }
                }
            }
        }
        cleaned[field] = sanitized;
    }

    if (errors.length > 0) {
        logger.warn("Validation failed", { errors });
        return { success: false, errors };
    }

    try {
        const record = db.insert("submissions", cleaned);
        auditTrail.push(`created: ${record.id}`);

        if (cleaned.priority === "urgent") {
            shouldNotify = true;
            notifyTarget = cleaned.assignee || "default";
        }

        if (shouldNotify && notifyTarget) {
            try {
                mailer.send(notifyTarget, {
                    subject: `New submission: ${record.id}`,
                    body: JSON.stringify(cleaned),
                });
                auditTrail.push(`notified: ${notifyTarget}`);
            } catch (mailErr) {
                logger.error("Mail failed", mailErr);
                auditTrail.push(`mail_failed: ${notifyTarget}`);
            }
        }
    } catch (dbErr) {
        logger.error("DB insert failed", dbErr);
        return { success: false, errors: [{ field: "_db", message: "save failed" }] };
    }

    return { success: true, audit: auditTrail };
}

module.exports = { hello, processFormSubmission };
