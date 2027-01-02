-- Drop the bulk shelter tables after the Worker reads shards instead of D1.
-- Apply only after the free-tier write quota has reset. Do not run this from a
-- push to main before that reset.
DROP TABLE IF EXISTS points;
DROP TABLE IF EXISTS streets;
DROP TABLE IF EXISTS districts;
DROP TABLE IF EXISTS places;
DROP TABLE IF EXISTS woj_hubs;
DROP TABLE IF EXISTS shelter_cells;
