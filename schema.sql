-- Supabase price table for the check_price MCP tool.
-- Run this in the Supabase SQL Editor (project: cyeicaisjfttxpaxtxcc).
-- The MCP tool reads ONLY from this table and never invents prices.

CREATE TABLE IF NOT EXISTS prices (
    id BIGSERIAL PRIMARY KEY,
    item TEXT NOT NULL,
    unit TEXT NOT NULL,
    county TEXT NOT NULL,
    price_kes NUMERIC NOT NULL,
    source TEXT NOT NULL,
    date_checked DATE NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- One current price per (item, unit, county); re-insert to refresh.
CREATE UNIQUE INDEX IF NOT EXISTS prices_item_unit_county_key
    ON prices (item, unit, county);

-- Helpful index for the check_price lookup.
CREATE INDEX IF NOT EXISTS prices_lookup_idx
    ON prices (item, unit, county, date_checked DESC);

-- Enable Realtime (optional, for live price updates). Not required by the tool.
-- alter publication supabase_realtime add table prices;
