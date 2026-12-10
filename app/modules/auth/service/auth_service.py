from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID

from app.modules.customers.api import Customer, CustomerRepository, RecipientRepository
from app.modules.wallets.api import WalletService
from app.shared.config import get_settings
from app.shared.db.transaction import transactional

from ..domain.errors import EmailTaken, InvalidCredentials
from ..domain.ports import CredentialRepository, RevokedTokenRepository
from ..internal.passwords import dummy_verify, hash_password, verify_password
from ..internal.tokens import create_access_token, decode_access_token


@dataclass(frozen=True, slots=True)
class RegisterCommand:
    full_name: str
    email: str
    password: str


@dataclass(frozen=True, slots=True)
class LoginCommand:
    email: str
    password: str


@dataclass(frozen=True, slots=True)
class TokenResult:
    access_token: str
    token_type: str
    expires_in: int


@dataclass(frozen=True, slots=True)
class RegisterResult:
    customer: Customer
    token: TokenResult
    balance: Decimal


class AuthService:
    def __init__(
        self,
        customers: CustomerRepository,
        recipients: RecipientRepository,
        credentials: CredentialRepository,
        revoked_tokens: RevokedTokenRepository,
        wallets: WalletService,
    ) -> None:
        self._customers = customers
        self._recipients = recipients
        self._credentials = credentials
        self._revoked_tokens = revoked_tokens
        self._wallets = wallets

    @transactional
    async def register(self, cmd: RegisterCommand) -> RegisterResult:
        existing = await self._customers.find_by_email(cmd.email)
        if existing is not None:
            raise EmailTaken()

        customer = await self._customers.add(cmd.full_name, cmd.email)

        password_hash = hash_password(cmd.password)
        await self._credentials.insert(customer.id, password_hash)

        all_ids = await self._customers.list_all_ids()
        rows: list[tuple[UUID, UUID, str]] = []
        for other_id in all_ids:
            if other_id == customer.id:
                continue
            other = await self._customers.find_by_id(other_id)
            if other is None:
                continue
            rows.append((customer.id, other_id, other.full_name))
            rows.append((other_id, customer.id, cmd.full_name))
        if rows:
            await self._recipients.add_many(rows)

        settings = get_settings()
        wallet, _entry = await self._wallets.create_wallet(
            customer.id, settings.demo_starting_balance
        )
        token_str, _jti = create_access_token(
            customer.id,
            secret=settings.jwt_secret.get_secret_value(),
            ttl_seconds=settings.jwt_ttl_seconds,
        )

        return RegisterResult(
            customer=customer,
            token=TokenResult(
                access_token=token_str,
                token_type="Bearer",
                expires_in=settings.jwt_ttl_seconds,
            ),
            balance=wallet.balance,
        )

    @transactional(read_only=True)
    async def login(self, cmd: LoginCommand) -> TokenResult:
        customer = await self._customers.find_by_email(cmd.email)
        if customer is None:
            dummy_verify()
            raise InvalidCredentials()

        password_hash = await self._credentials.find_hash(customer.id)
        if password_hash is None or not verify_password(password_hash, cmd.password):
            raise InvalidCredentials()

        settings = get_settings()
        token_str, _jti = create_access_token(
            customer.id,
            secret=settings.jwt_secret.get_secret_value(),
            ttl_seconds=settings.jwt_ttl_seconds,
        )
        return TokenResult(
            access_token=token_str,
            token_type="Bearer",
            expires_in=settings.jwt_ttl_seconds,
        )

    @transactional
    async def logout(self, jti: UUID, customer_id: UUID, expires_at: datetime) -> None:
        await self._revoked_tokens.revoke(jti, customer_id, expires_at)

    async def is_token_revoked(self, jti: UUID) -> bool:
        return await self._revoked_tokens.is_revoked(jti)
