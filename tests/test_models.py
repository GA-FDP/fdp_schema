# Copyright 2024 General Atomics
# Licensed under the Apache License, Version 2.0.

"""Tests for fdp_schema.models — pure pydantic validation, no I/O."""

import pytest
from pydantic import ValidationError


class TestAuthHint:
    def test_bearer_token_with_env(self):
        from fdp_schema.models import AuthHint
        a = AuthHint(kind="bearer_token", env="BEARER_TOKEN")
        assert a.kind == "bearer_token"
        assert a.env == "BEARER_TOKEN"
        assert a.path is None

    def test_password_file_with_path(self):
        from fdp_schema.models import AuthHint
        a = AuthHint(kind="password_file", path="~/.fdp/token")
        assert a.kind == "password_file"
        assert a.path == "~/.fdp/token"

    def test_kind_none(self):
        from fdp_schema.models import AuthHint
        a = AuthHint(kind="none")
        assert a.kind == "none"

    def test_unknown_kind_rejected(self):
        from fdp_schema.models import AuthHint
        with pytest.raises(ValidationError):
            AuthHint(kind="oauth2")


class TestMdsTreeLocator:
    def test_minimal(self):
        from fdp_schema.models import MdsTreeLocator
        m = MdsTreeLocator(
            name="main",
            transport="pelican",
            search_path=["pelican://host/tree1", "pelican://host/tree2"],
        )
        assert m.kind == "mds_tree"
        assert m.search_path == ["pelican://host/tree1", "pelican://host/tree2"]
        assert m.auth is None

    def test_with_auth(self):
        from fdp_schema.models import MdsTreeLocator, AuthHint
        m = MdsTreeLocator(
            name="main",
            transport="pelican",
            search_path=["pelican://host/tree"],
            auth=AuthHint(kind="bearer_token", env="BEARER_TOKEN"),
        )
        assert m.auth.kind == "bearer_token"

    def test_kind_immutable_via_init(self):
        # Pydantic accepts the literal default; explicit kind=mds_tree also ok.
        from fdp_schema.models import MdsTreeLocator
        m = MdsTreeLocator(
            kind="mds_tree", name="main", transport="pelican", search_path=[]
        )
        assert m.kind == "mds_tree"

    def test_unknown_transport_rejected(self):
        from fdp_schema.models import MdsTreeLocator
        with pytest.raises(ValidationError):
            MdsTreeLocator(name="main", transport="smb", search_path=[])


class TestPtDataIndexedLocator:
    def test_minimal(self):
        from fdp_schema.models import PtDataIndexedLocator
        p = PtDataIndexedLocator(
            name="main",
            transport="pelican",
            index_dir="pelican://host/index",
        )
        assert p.kind == "ptdata_indexed"
        assert p.index_dir == "pelican://host/index"

    def test_ptdata_locator_index_pattern_optional_and_settable(self):
        from fdp_schema import PtDataIndexedLocator
        # Defaults to None (backward compatible: pinned index_dir).
        p = PtDataIndexedLocator(name="main", transport="pelican",
                                 index_dir="pelican://host/index")
        assert p.index_pattern is None
        # Can be set to a glob.
        p2 = PtDataIndexedLocator(name="main", transport="pelican",
                                  index_dir="pelican://host/index",
                                  index_pattern="json_indexes_*")
        assert p2.index_pattern == "json_indexes_*"


class TestSqlLocator:
    def test_mssql_full(self):
        from fdp_schema.models import SqlLocator
        s = SqlLocator(
            name="d3drdb",
            driver="mssql",
            host="d3drdb.gat.com",
            port=8001,
            database="d3drdb",
            tdsver="7.0",
        )
        assert s.kind == "sql"
        assert s.host == "d3drdb.gat.com"
        assert s.port == 8001
        assert s.tdsver == "7.0"

    def test_unknown_driver_rejected(self):
        from fdp_schema.models import SqlLocator
        with pytest.raises(ValidationError):
            SqlLocator(name="x", driver="oracle", host="h", database="d")


class TestLocatorDispatch:
    """The Locator union must dispatch on `kind` to the right subtype."""

    def test_dispatch_mds_tree(self):
        from pydantic import TypeAdapter
        from fdp_schema.models import Locator, MdsTreeLocator
        adapter = TypeAdapter(Locator)
        loc = adapter.validate_python(
            {"kind": "mds_tree", "name": "main", "transport": "pelican",
             "search_path": ["url1"]}
        )
        assert isinstance(loc, MdsTreeLocator)

    def test_dispatch_ptdata(self):
        from pydantic import TypeAdapter
        from fdp_schema.models import Locator, PtDataIndexedLocator
        adapter = TypeAdapter(Locator)
        loc = adapter.validate_python(
            {"kind": "ptdata_indexed", "name": "main",
             "transport": "pelican", "index_dir": "u"}
        )
        assert isinstance(loc, PtDataIndexedLocator)

    def test_dispatch_sql(self):
        from pydantic import TypeAdapter
        from fdp_schema.models import Locator, SqlLocator
        adapter = TypeAdapter(Locator)
        loc = adapter.validate_python(
            {"kind": "sql", "name": "d", "driver": "mssql",
             "host": "h", "database": "d"}
        )
        assert isinstance(loc, SqlLocator)

    def test_unknown_kind_rejected(self):
        from pydantic import TypeAdapter, ValidationError
        from fdp_schema.models import Locator
        adapter = TypeAdapter(Locator)
        with pytest.raises(ValidationError):
            adapter.validate_python({"kind": "kafka", "name": "x"})

    def test_dispatch_zarr_store(self):
        from pydantic import TypeAdapter
        from fdp_schema.models import Locator, ZarrStoreLocator
        adapter = TypeAdapter(Locator)
        loc = adapter.validate_python(
            {"kind": "zarr_store", "name": "main", "protocol": "s3",
             "base_url": "s3://b/p"}
        )
        assert isinstance(loc, ZarrStoreLocator)

    def test_dispatch_http_catalog(self):
        from pydantic import TypeAdapter
        from fdp_schema.models import Locator, HttpCatalogLocator
        adapter = TypeAdapter(Locator)
        loc = adapter.validate_python(
            {"kind": "http_catalog", "name": "m",
             "base_url": "https://h", "shots_path": "p"}
        )
        assert isinstance(loc, HttpCatalogLocator)


class TestTokamak:
    def test_minimal(self):
        from fdp_schema.models import Tokamak
        t = Tokamak(name="x")
        assert t.schema_version == 1
        assert t.name == "x"
        assert t.description == ""
        assert t.locators == []
        assert t.extra_env == {}

    def test_full(self):
        from fdp_schema.models import (
            Tokamak, MdsTreeLocator, PtDataIndexedLocator
        )
        t = Tokamak(
            name="d3d",
            description="DIII-D",
            pelican_root="pelican://host/d3d",
            origin_server="root://host:8443",
            locators=[
                MdsTreeLocator(name="main", transport="pelican",
                               search_path=["u"]),
                PtDataIndexedLocator(name="main", transport="pelican",
                                     index_dir="u"),
            ],
            extra_env={"D3DATA": "yes"},
        )
        assert t.name == "d3d"
        assert len(t.locators) == 2
        assert t.locators[0].kind == "mds_tree"
        assert t.locators[1].kind == "ptdata_indexed"
        assert t.extra_env == {"D3DATA": "yes"}

    def test_locator_dispatch_from_dict(self):
        from fdp_schema.models import Tokamak, MdsTreeLocator
        t = Tokamak.model_validate({
            "name": "x",
            "locators": [
                {"kind": "mds_tree", "name": "main", "transport": "pelican",
                 "search_path": ["u"]},
            ],
        })
        assert isinstance(t.locators[0], MdsTreeLocator)

    def test_schema_version_must_be_1(self):
        from fdp_schema.models import Tokamak
        with pytest.raises(ValidationError):
            Tokamak(schema_version=2, name="x")

    def test_extra_env_rejects_non_string_values(self):
        from fdp_schema.models import Tokamak
        with pytest.raises(ValidationError):
            Tokamak(name="x", extra_env={"K": 42})

    def test_default_llm_preset_field(self):
        from fdp_schema.models import Tokamak
        # Default is None.
        t = Tokamak(name="x")
        assert t.default_llm_preset is None
        # Accepts a string.
        t = Tokamak(name="x", default_llm_preset="amsc")
        assert t.default_llm_preset == "amsc"
        # YAML-style round-trip.
        t2 = Tokamak.model_validate(
            {"name": "x", "default_llm_preset": "amsc"}
        )
        assert t2.default_llm_preset == "amsc"


class TestZarrStoreLocator:
    def test_minimal(self):
        from fdp_schema.models import ZarrStoreLocator
        z = ZarrStoreLocator(
            name="main", protocol="s3",
            base_url="s3://mast/level2/shots",
            endpoint="https://s3.echo.stfc.ac.uk",
        )
        assert z.kind == "zarr_store"
        assert z.protocol == "s3"
        assert z.base_url == "s3://mast/level2/shots"
        assert z.file_name_format == "{shot}.zarr"   # default
        assert z.endpoint == "https://s3.echo.stfc.ac.uk"
        assert z.auth is None

    def test_unknown_protocol_rejected(self):
        from fdp_schema.models import ZarrStoreLocator
        with pytest.raises(ValidationError):
            ZarrStoreLocator(name="main", protocol="ftp",
                             base_url="x://y")

    def test_auth_none(self):
        from fdp_schema.models import ZarrStoreLocator, AuthHint
        z = ZarrStoreLocator(name="m", protocol="https",
                             base_url="https://h/p",
                             auth=AuthHint(kind="none"))
        assert z.auth.kind == "none"


class TestHttpCatalogLocator:
    def test_minimal(self):
        from fdp_schema.models import HttpCatalogLocator
        c = HttpCatalogLocator(
            name="metadata", base_url="https://mastapp.site",
            shots_path="parquet/level2/shots",
            signals_path="parquet/level2/signals",
        )
        assert c.kind == "http_catalog"
        assert c.base_url == "https://mastapp.site"
        assert c.shots_path == "parquet/level2/shots"
        assert c.signals_path == "parquet/level2/signals"

    def test_signals_path_optional(self):
        from fdp_schema.models import HttpCatalogLocator
        c = HttpCatalogLocator(name="m", base_url="https://h",
                               shots_path="p")
        assert c.signals_path is None


class TestPackageExports:
    def test_new_locators_exported(self):
        import fdp_schema
        assert hasattr(fdp_schema, "ZarrStoreLocator")
        assert hasattr(fdp_schema, "HttpCatalogLocator")
        from fdp_schema import ZarrStoreLocator, HttpCatalogLocator  # noqa


class TestSqlSnapshotLocator:
    def test_full(self):
        from fdp_schema.models import SqlSnapshotLocator, AuthHint
        s = SqlSnapshotLocator(
            name="d3drdb",
            base_url="pelican://osg-htc.org:443/fdp-d3d/metadata/d3drdb",
            id_pattern="d3drdb_*",
            auth=AuthHint(kind="bearer_token", env="BEARER_TOKEN"),
        )
        assert s.kind == "sql_snapshot"
        assert s.base_url.startswith("pelican://")
        assert s.id_pattern == "d3drdb_*"
        assert s.auth.env == "BEARER_TOKEN"

    def test_id_pattern_is_required(self):
        from fdp_schema.models import SqlSnapshotLocator
        with pytest.raises(ValidationError):
            SqlSnapshotLocator(name="d3drdb", base_url="https://x/y")

    def test_dispatches_through_the_locator_union(self):
        from pydantic import TypeAdapter
        from fdp_schema.models import Locator, SqlSnapshotLocator
        loc = TypeAdapter(Locator).validate_python({
            "kind": "sql_snapshot", "name": "d3drdb",
            "base_url": "https://x/y", "id_pattern": "d3drdb_*",
        })
        assert isinstance(loc, SqlSnapshotLocator)

    def test_same_name_as_a_sql_locator_is_allowed(self):
        # The live database and its snapshots share a name on purpose:
        # that pairing is how a client finds the live counterpart.
        from fdp_schema.models import Tokamak
        t = Tokamak(name="d3d", locators=[
            {"kind": "sql", "name": "d3drdb", "driver": "mssql",
             "host": "h", "database": "d"},
            {"kind": "sql_snapshot", "name": "d3drdb",
             "base_url": "https://x/y", "id_pattern": "d3drdb_*"},
        ])
        assert [l.kind for l in t.locators] == ["sql", "sql_snapshot"]


class TestMdsipLocator:
    def test_full(self):
        from fdp_schema.models import MdsipLocator, AuthHint
        m = MdsipLocator(
            name="main",
            url="fdp://fdp-d3d-origin.nationalresearchplatform.org:8443/mdsip",
            auth=AuthHint(kind="bearer_token", env="BEARER_TOKEN"),
        )
        assert m.kind == "mdsip"
        assert m.url.startswith("fdp://")
        assert m.auth.env == "BEARER_TOKEN"

    def test_url_is_required(self):
        from fdp_schema.models import MdsipLocator
        with pytest.raises(ValidationError):
            MdsipLocator(name="main")

    def test_dispatches_through_the_locator_union(self):
        from pydantic import TypeAdapter
        from fdp_schema.models import Locator, MdsipLocator
        loc = TypeAdapter(Locator).validate_python({
            "kind": "mdsip", "name": "main", "url": "fdp://h:8443/mdsip",
        })
        assert isinstance(loc, MdsipLocator)

    def test_sits_beside_an_mds_tree_locator(self):
        # A device may offer both: tree files over Pelican and an mdsip relay.
        from fdp_schema.models import Tokamak, MdsipLocator, MdsTreeLocator
        t = Tokamak(name="d3d", locators=[
            {"kind": "mds_tree", "name": "main", "transport": "pelican",
             "search_path": ["pelican://osg-htc.org:443/fdp-d3d/x/~t"]},
            {"kind": "mdsip", "name": "main", "url": "fdp://h:8443/mdsip"},
        ])
        assert [type(l) for l in t.locators] == [MdsTreeLocator, MdsipLocator]

    def test_exported(self):
        from fdp_schema import MdsipLocator  # noqa: F401


class TestCmfStoreLocator:
    URL = "https://fdp-d3d-origin.nationalresearchplatform.org:8443/fdp-d3d"

    def test_defaults(self):
        from fdp_schema.models import CmfStoreLocator
        c = CmfStoreLocator(name="main", write_url=self.URL)
        assert c.kind == "cmf_store"
        assert c.store_path == "/cmf/store"
        assert c.users_path == "/users"
        assert c.auth is None

    def test_write_url_is_required(self):
        from fdp_schema.models import CmfStoreLocator
        with pytest.raises(ValidationError):
            CmfStoreLocator(name="main")

    def test_write_url_must_be_https(self):
        # Writes go to the origin directly; a pelican:// or http:// URL here
        # would route them through caches or in clear text.
        from fdp_schema.models import CmfStoreLocator
        for bad in ("pelican://osg-htc.org:443/fdp-d3d", "http://h:8443/fdp-d3d",
                    "https://", "https:///", "https://h:8443/fdp-d3d?x=1",
                    "https://h:8443/fdp-d3d#f"):
            with pytest.raises(ValidationError):
                CmfStoreLocator(name="main", write_url=bad)

    def test_write_url_trailing_slash_is_dropped(self):
        from fdp_schema.models import CmfStoreLocator
        c = CmfStoreLocator(name="main", write_url=self.URL + "/")
        assert c.write_url == self.URL

    def test_paths_must_be_namespace_paths(self):
        from fdp_schema.models import CmfStoreLocator
        for field in ("store_path", "users_path"):
            for bad in ("cmf/store", "/", "/cmf/store/", "/cmf//store",
                        "/cmf/../x", "/cmf/./store", "/cmf/store ",
                        "/cmf/st ore", "/cmf/store\n"):
                with pytest.raises(ValidationError):
                    CmfStoreLocator(name="main", write_url=self.URL, **{field: bad})

    def test_dispatches_through_the_locator_union(self):
        from pydantic import TypeAdapter
        from fdp_schema.models import Locator, CmfStoreLocator
        loc = TypeAdapter(Locator).validate_python({
            "kind": "cmf_store", "name": "main", "write_url": self.URL,
        })
        assert isinstance(loc, CmfStoreLocator)

    def test_sits_beside_other_locators(self):
        from fdp_schema.models import Tokamak, CmfStoreLocator, MdsipLocator
        t = Tokamak(name="d3d", locators=[
            {"kind": "mdsip", "name": "main", "url": "fdp://h:8443/mdsip"},
            {"kind": "cmf_store", "name": "main", "write_url": self.URL},
        ])
        assert [type(l) for l in t.locators] == [MdsipLocator, CmfStoreLocator]

    def test_exported(self):
        from fdp_schema import CmfStoreLocator  # noqa: F401


class TestCmfServerLocator:
    URL = "http://awesome.sdsc.edu:8089"

    def test_defaults(self):
        from fdp_schema.models import CmfServerLocator
        c = CmfServerLocator(name="main", url=self.URL)
        assert c.kind == "cmf_server"
        assert c.url == self.URL
        assert c.device_client_id is None

    def test_url_is_required(self):
        from fdp_schema.models import CmfServerLocator
        with pytest.raises(ValidationError):
            CmfServerLocator(name="main")

    def test_http_and_https_are_accepted(self):
        # http is allowed on purpose: the SDSC server has no TLS yet. fdp, not the
        # schema, refuses to send a password over plain http.
        from fdp_schema.models import CmfServerLocator
        for good in ("http://awesome.sdsc.edu:8089", "https://cmf.example.org",
                     "https://example.org/cmf", "http://localhost:8080",
                     "http://127.0.0.1:8080", "http://[::1]:8080"):
            assert CmfServerLocator(name="main", url=good).url == good

    def test_scheme_is_lowercased(self):
        from fdp_schema.models import CmfServerLocator
        assert CmfServerLocator(name="main", url="HTTP://h:8089").url == "http://h:8089"
        assert CmfServerLocator(name="main", url="HTTPS://h:8089/").url == "https://h:8089"

    def test_trailing_slash_is_dropped(self):
        from fdp_schema.models import CmfServerLocator
        c = CmfServerLocator(name="main", url=self.URL + "/")
        assert c.url == self.URL

    def test_url_must_be_http_or_https_with_a_host(self):
        from fdp_schema.models import CmfServerLocator
        for bad in ("ftp://h/x", "pelican://osg-htc.org:443/fdp-d3d",
                    "awesome.sdsc.edu:8089", "http://", "https:///cmf",
                    "http://h:notaport", "http://h:8089?x=1", "http://h:8089#f",
                    "http://h :8089", "http://h:8089/a b", "",
                    "http://h/?", "http://h/#", "http://h:", "http://h:0"):
            with pytest.raises(ValidationError):
                CmfServerLocator(name="main", url=bad)

    def test_credentials_in_the_url_are_rejected(self):
        # A catalog is shipped in a public package; a password in it would leak.
        from fdp_schema.models import CmfServerLocator
        for bad in ("http://user:pw@awesome.sdsc.edu:8089",
                    "https://user@cmf.example.org",
                    "https://:pw@cmf.example.org"):
            with pytest.raises(ValidationError) as exc:
                CmfServerLocator(name="main", url=bad)
            assert "credentials" in str(exc.value)

    def test_device_client_id(self):
        from fdp_schema.models import CmfServerLocator
        c = CmfServerLocator(name="main", url=self.URL, device_client_id="fdp-cli")
        assert c.device_client_id == "fdp-cli"

    def test_device_client_id_must_be_a_plain_token(self):
        from fdp_schema.models import CmfServerLocator
        for bad in ("", " ", "fdp cli", "fdp-cli\n"):
            with pytest.raises(ValidationError):
                CmfServerLocator(name="main", url=self.URL, device_client_id=bad)

    def test_dispatches_through_the_locator_union(self):
        from pydantic import TypeAdapter
        from fdp_schema.models import Locator, CmfServerLocator
        loc = TypeAdapter(Locator).validate_python({
            "kind": "cmf_server", "name": "main", "url": self.URL,
        })
        assert isinstance(loc, CmfServerLocator)

    def test_sits_beside_other_locators(self):
        from fdp_schema.models import Tokamak, CmfServerLocator, CmfStoreLocator
        t = Tokamak(name="d3d", locators=[
            {"kind": "cmf_store", "name": "main",
             "write_url": "https://fdp-d3d-origin.nationalresearchplatform.org:8443/fdp-d3d"},
            {"kind": "cmf_server", "name": "main", "url": self.URL},
        ])
        assert [type(l) for l in t.locators] == [CmfStoreLocator, CmfServerLocator]

    def test_exported(self):
        from fdp_schema import CmfServerLocator  # noqa: F401
