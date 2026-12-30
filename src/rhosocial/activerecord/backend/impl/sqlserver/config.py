# src/rhosocial/activerecord/backend/impl/sqlserver/config.py
"""
SQL Server connection configuration.

This module provides configuration classes for SQL Server database connections,
supporting both Windows Authentication and SQL Server Authentication.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, Optional
from rhosocial.activerecord.backend.config import ConnectionConfig


@dataclass
class SQLServerConnectionConfig(ConnectionConfig):
    """SQL Server connection configuration.
    
    Supports connection via ODBC driver with full configuration options
    for various authentication modes and connection settings.
    
    Attributes:
        host: Database server hostname or IP address
        port: Database server port (default: 1433)
        database: Database name
        deployment_target: Deployment target label used for capability gates
        username: Username for SQL Server Authentication
        password: Password for SQL Server Authentication
        trusted_connection: Use Windows Authentication
        driver: ODBC driver name
        encrypt: Encrypt connection (recommended for production)
        trust_server_certificate: Trust server certificate
        timeout: Connection timeout in seconds
        query_timeout: Query timeout in seconds (0 = no limit)
        autocommit: Auto-commit mode
        charset: Character encoding
        pool_size: Connection pool size (ODBC)
        pool_timeout: Pool timeout in seconds
        options: Additional ODBC options
    
    Example:
        # Windows Authentication
        config = SQLServerConnectionConfig(
            host="localhost",
            database="mydb",
            trusted_connection=True
        )
        
        # SQL Authentication
        config = SQLServerConnectionConfig(
            host="localhost",
            database="mydb",
            username="sa",
            password="password123"
        )
        
        # Get connection string
        conn_str = config.create_connection_string()
    """
    
    host: str = "localhost"
    port: int = 1433
    database: str = ""

    username: Optional[str] = None
    password: Optional[str] = None

    trusted_connection: bool = False

    driver: str = "ODBC Driver 17 for SQL Server"

    encrypt: bool = True
    encrypt_connection: Optional[bool] = None
    trust_server_certificate: bool = False

    # Client certificate (mutual TLS). The ODBC driver reads these straight
    # from the filesystem, so they are PEM/PFX paths rather than material.
    client_certificate: Optional[str] = None
    client_key: Optional[str] = None
    client_key_password: Optional[str] = None
    # Overrides the name matched against the server certificate. Required when
    # the certificate CN is not the host name being connected to.
    host_name_in_certificate: Optional[str] = None

    timeout: int = 30
    query_timeout: int = 0

    autocommit: bool = True

    charset: str = "UTF-8"

    pool_size: int = 5
    pool_timeout: int = 30

    options: Dict[str, Any] = field(default_factory=dict)
    deployment_target: str = "sqlserver"

    def __post_init__(self):
        super().__post_init__()
        if self.encrypt_connection is not None:
            self.encrypt = self.encrypt_connection
            self.encrypt_connection = None

    def create_connection_string(self) -> str:
        """Create the ODBC connection string from the configuration.
        
        Assembles an ODBC connection string suitable for use with pyodbc.
        
        Returns:
            ODBC connection string
        
        Example:
            >>> config = SQLServerConnectionConfig(
            ...     host="localhost",
            ...     database="mydb",
            ...     trusted_connection=True
            ... )
            >>> config.create_connection_string()
            "DRIVER={ODBC Driver 17 for SQL Server};SERVER=localhost,1433;DATABASE=mydb;Trusted_Connection=yes;Encrypt=yes;TrustServerCertificate=no;Connection Timeout=30"
        """
        parts = []
        
        parts.append(f"DRIVER={{{self.driver}}}")
        
        if self.host.lower().startswith("(localdb)"):
            parts.append(f"SERVER={self.host}")
        else:
            parts.append(f"SERVER={self.host},{self.port}")
        
        parts.append(f"DATABASE={self.database}")
        
        if self.trusted_connection:
            parts.append("Trusted_Connection=yes")
        else:
            if self.username:
                parts.append(f"UID={self.username}")
            if self.password:
                parts.append(f"PWD={self.password}")
        
        legacy_drivers = ["SQL Server", "SQL Server Native Client 11.0"]
        if self.driver not in legacy_drivers:
            parts.append(f"Encrypt={'yes' if self.encrypt else 'no'}")
            parts.append(f"TrustServerCertificate={'yes' if self.trust_server_certificate else 'no'}")

        parts.append(f"Connection Timeout={self.timeout}")
        
        if self.charset and self.charset.upper() != "UTF-8":
            parts.append(f"CharacterSet={self.charset}")

        if self.client_certificate:
            parts.append(f"ClientCertificate={self.client_certificate}")
        if self.client_key:
            parts.append(f"ClientKey={self.client_key}")
        if self.client_key_password:
            parts.append(f"ClientKeyPassword={self.client_key_password}")
        if self.host_name_in_certificate:
            parts.append(f"HostNameInCertificate={self.host_name_in_certificate}")

        for key, value in self.options.items():
            if value is not None:
                parts.append(f"{key}={value}")
        
        return ";".join(parts)
    
    def validate_config(self) -> None:
        """Validate configuration for common issues.
        
        Raises:
            ValueError: If configuration is invalid
        """
        if not self.trusted_connection:
            if not self.username or not self.password:
                raise ValueError(
                    "Either trusted_connection must be True, "
                    "or both username and password must be provided"
                )
        
        if self.encrypt and self.trust_server_certificate:
            import warnings
            warnings.warn(
                "trust_server_certificate=True with encrypt=True is not recommended "
                "for production environments. It disables certificate validation.",
                UserWarning,
                stacklevel=2
            )

        if self.client_key and not self.client_certificate:
            raise ValueError(
                "client_key requires client_certificate for SQL Server connections"
            )
    
    def __repr__(self) -> str:
        """Return safe string representation (password masked)."""
        safe_dict = self.to_dict()
        if safe_dict.get("password"):
            safe_dict["password"] = "***MASKED***"
        return f"SQLServerConnectionConfig({safe_dict})"
