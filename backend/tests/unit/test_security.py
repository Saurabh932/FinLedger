from app.core.security import hash_password, verify_password


def test_hash_password_returns_different_value_from_plaintext():
    password = "FinLedger@Secure123"

    hashed_password = hash_password(password)

    assert hashed_password != password


def test_hash_password_generates_unique_hashes():
    password = "FinLedger@Secure123"

    first_hash = hash_password(password)
    second_hash = hash_password(password)

    # Argon2 uses a random salt, so identical passwords get different hashes.
    assert first_hash != second_hash


def test_verify_password_with_correct_password():
    password = "FinLedger@Secure123"
    hashed_password = hash_password(password)

    assert verify_password(password, hashed_password) is True


def test_verify_password_with_incorrect_password():
    hashed_password = hash_password("FinLedger@Secure123")

    assert verify_password("WrongPassword123", hashed_password) is False
