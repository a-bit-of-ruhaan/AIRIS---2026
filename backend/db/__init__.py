"""Database connection, schema initialisation, and origin isolation guards."""

from db.connection import (
    DEFAULT_REAL_DB,
    DEFAULT_SYNTHETIC_DB,
    SCHEMA_VERSION,
    DataOrigin,
    DataOriginError,
    PeriodType,
    assert_origin_compatible,
    get_meta_value,
    get_period_type,
    get_ro_connection,
    get_rw_connection,
    init_database,
    validate_data_origin,
)

__all__ = [
    "DEFAULT_REAL_DB",
    "DEFAULT_SYNTHETIC_DB",
    "SCHEMA_VERSION",
    "DataOrigin",
    "DataOriginError",
    "PeriodType",
    "assert_origin_compatible",
    "get_meta_value",
    "get_period_type",
    "get_ro_connection",
    "get_rw_connection",
    "init_database",
    "validate_data_origin",
]
