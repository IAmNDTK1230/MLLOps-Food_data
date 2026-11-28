"""dbt command entry point with process-wide network denial; no production credentials."""

import sys


def main():
    def deny_network(event, args):
        if event in {"socket.connect", "socket.getaddrinfo"}:
            raise RuntimeError("OFFLINE_DBT_NETWORK_DENIED")

    sys.addaudithook(deny_network)
    if sys.argv[1:2] == ["compile"]:
        from dbt.adapters.snowflake import SnowflakeAdapter

        # Compile against an explicitly empty CI catalog. is_incremental() must
        # not introspect a live warehouse to choose the create-table branch.
        # The network denial still applies to every adapter and worker thread.
        SnowflakeAdapter.get_relation = lambda self, *args, **kwargs: None
    from dbt.cli.main import dbtRunner

    result = dbtRunner().invoke(sys.argv[1:])
    return 0 if result.success else 1


if __name__ == "__main__":
    raise SystemExit(main())
