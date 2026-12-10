def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    if len(local) <= 1:
        masked_local = local
    else:
        masked_local = local[0] + "***"
    return f"{masked_local}@{domain}"
