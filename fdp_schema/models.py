# Copyright 2024 General Atomics
# Licensed under the Apache License, Version 2.0.

"""Pydantic models for the fdp_schema catalog format."""

from typing import Annotated, Literal, Union
from urllib.parse import urlsplit
from pydantic import BaseModel, Field, field_validator


class AuthHint(BaseModel):
    """Tells consumers what credential to expect. Mechanism is out-of-band:
    the credential itself lives in an env var (`env=...`) or a file
    (`path=...`); this object never holds secrets."""

    kind: Literal["bearer_token", "password_file", "none"]
    env: str | None = None
    path: str | None = None


class MdsTreeLocator(BaseModel):
    """A search path of base URLs (with MDSplus tree-path tokens like ~t)
    consulted in order when opening an MDSplus tree."""

    kind: Literal["mds_tree"] = "mds_tree"
    name: str
    transport: Literal["pelican", "xrootd", "local"]
    search_path: list[str]
    auth: AuthHint | None = None


class PtDataIndexedLocator(BaseModel):
    """A PTData (shot, pointname) → shotfile resolution via a JSON index."""

    kind: Literal["ptdata_indexed"] = "ptdata_indexed"
    name: str
    transport: Literal["pelican", "xrootd", "local"]
    index_dir: str
    # Optional glob (e.g. "json_indexes_*"). When set, index_dir is treated
    # as a PARENT and the latest matching subdir is selected at read time by
    # the consumers (ptdata JsonIndexPlugin / PtDataResolver). When None,
    # index_dir is used verbatim (a pinned, exact directory).
    index_pattern: str | None = None
    auth: AuthHint | None = None


class SqlLocator(BaseModel):
    """A SQL database holding shot metadata. v1 implements mssql only."""

    kind: Literal["sql"] = "sql"
    name: str
    driver: Literal["mssql", "postgres", "sqlite"]
    host: str
    port: int | None = None
    database: str
    tdsver: str | None = None
    auth: AuthHint | None = None


class SqlSnapshotLocator(BaseModel):
    """Published, immutable snapshots of a SQL database: one directory per
    snapshot under `base_url`, each holding `manifest.json` and per-table
    Parquet, read remotely by HTTP range request. `id_pattern` is a glob
    that picks snapshot directories out of a listing of `base_url`, so
    anything else beside them is ignored. Collation and other per-snapshot
    properties live in the manifest, not here."""

    kind: Literal["sql_snapshot"] = "sql_snapshot"
    name: str
    base_url: str
    id_pattern: str
    auth: AuthHint | None = None


class ZarrStoreLocator(BaseModel):
    """A Zarr object store with one store per shot, addressed by a base
    URL plus a per-shot filename template. `protocol` selects the fsspec
    backend; `endpoint` supplies the object-store host for non-AWS S3
    (e.g. STFC Echo)."""

    kind: Literal["zarr_store"] = "zarr_store"
    name: str
    protocol: Literal["https", "s3", "file"]
    base_url: str
    file_name_format: str = "{shot}.zarr"
    endpoint: str | None = None
    auth: AuthHint | None = None


class HttpCatalogLocator(BaseModel):
    """An HTTP metadata catalog exposing shot/signal tables (e.g. parquet
    endpoints). Paths are templated relative to `base_url`."""

    kind: Literal["http_catalog"] = "http_catalog"
    name: str
    base_url: str
    shots_path: str
    signals_path: str | None = None
    auth: AuthHint | None = None


class MdsipLocator(BaseModel):
    """An MDSplus mdsip endpoint that evaluates TDI next to the data, as a
    connection string MDSplus understands (e.g. `fdp://host:8443/mdsip`,
    which MDSplus serves through the mdsip-fdp transport). Consumers prefer
    it to reading tree files when it is present."""

    kind: Literal["mdsip"] = "mdsip"
    name: str
    url: str
    auth: AuthHint | None = None


class CmfStoreLocator(BaseModel):
    """A device's shared append-only CMF/DVC store and per-user share areas.
    `store_path` and `users_path` are namespace paths; a user's area is
    `<users_path>/<login>`. Writes go to the origin directly at `write_url`
    (the namespace's HTTPS root on the origin), never through caches."""

    kind: Literal["cmf_store"] = "cmf_store"
    name: str
    write_url: str
    store_path: str = "/cmf/store"
    users_path: str = "/users"
    auth: AuthHint | None = None

    @field_validator("write_url")
    @classmethod
    def _https_only(cls, v: str) -> str:
        v = v.rstrip("/")
        u = urlsplit(v)
        if u.scheme != "https" or not u.netloc or u.query or u.fragment:
            raise ValueError("write_url must be an https:// URL on the origin, "
                             "with a host and no query or fragment")
        return v

    @field_validator("store_path", "users_path")
    @classmethod
    def _namespace_path(cls, v: str) -> str:
        if (not v.startswith("/") or v == "/" or v.endswith("/")
                or "//" in v or any(c.isspace() for c in v)
                or set(v.split("/")[1:]) & {".", ".."}):
            raise ValueError("must be a namespace path like /cmf/store: "
                             "a leading /, no trailing /, not / itself, "
                             "no empty, '.' or '..' segments, no whitespace")
        return v


Locator = Annotated[
    Union[
        MdsTreeLocator,
        PtDataIndexedLocator,
        SqlLocator,
        SqlSnapshotLocator,
        ZarrStoreLocator,
        HttpCatalogLocator,
        MdsipLocator,
        CmfStoreLocator,
    ],
    Field(discriminator="kind"),
]


class Tokamak(BaseModel):
    """One tokamak's data-locator catalog. Schema-versioned for forward
    compatibility — v2 (when it exists) will live as a separate class and
    the loader will dispatch on the declared version."""

    schema_version: Literal[1] = 1
    name: str
    description: str = ""
    pelican_root: str | None = None
    origin_server: str | None = None
    locators: list[Locator] = []
    extra_env: dict[str, str] = {}
    default_llm_preset: str | None = None
