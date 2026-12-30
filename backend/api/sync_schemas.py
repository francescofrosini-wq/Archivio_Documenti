"""Schemi Pydantic per le rotte API del Sync 2 PC cifrato Zero-Knowledge."""

from __future__ import annotations

from pydantic import BaseModel

from backend.storage.sync.crypto import KDF_MODE_ARGON2ID, KDF_MODE_RECOVERY


class EncFolderPayload(BaseModel):
    sync_enc_folder: str = ""


class EncPickFolderPayload(BaseModel):
    initial_dir: str = ""


class EncInitPayload(BaseModel):
    kdf_mode: str = KDF_MODE_RECOVERY
    secret_value: str = ""
    confirm_secret: str = ""
    acknowledge_loss: bool = False
    remember_local: bool = False
    reset_local_link: bool = False


class EncLinkPayload(BaseModel):
    secret_value: str = ""
    acknowledge_loss: bool = False
    remember_local: bool = False
    reset_local_link: bool = False


class EncUnlockPayload(BaseModel):
    secret_value: str = ""
    remember_local: bool = False


class EncLockPayload(BaseModel):
    forget_local: bool = False


class EncExportPayload(BaseModel):
    force_on_conflict: bool = False
    keep_history: int = 10


class EncImportPayload(BaseModel):
    force_on_conflict: bool = False
    allow_rollback: bool = False


class EncRotatePayload(BaseModel):
    new_kdf_mode: str = KDF_MODE_ARGON2ID
    new_secret_value: str = ""
    confirm_secret: str = ""
    acknowledge_loss: bool = False
    remember_local: bool = False


class EncGcPayload(BaseModel):
    dry_run: bool = True
    min_age_seconds: int = 86400
    confirm_delete: bool = False


class EncHistoryRestorePayload(BaseModel):
    history_id: str = ""
    confirm_rollback: bool = False
