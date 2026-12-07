# P0-DB-007-F

Rehearse request, approve, reject and receive for a sale from the main warehouse on unpublished PostgreSQL 029. Use the original order and authoritative customer account, preserve all tracked references, reserve requested quantity against the sold amount, and put only sellable units back into stock. Write the return, journal, stock, audit/outbox and command records atomically as applicable.

Accept via SQLite parity for mixed sellable/damaged returns, original pricing, overbooking and duplicate operation tests, isolation and scope guards, and rollback on closed period and after an injected outbox failure. Test from extracted ZIP. Roll back to the original isolated archive.
