GRANT USAGE ON SCHEMA customer TO lab;
GRANT SELECT ON ALL TABLES IN SCHEMA customer TO lab;
ALTER SCHEMA app OWNER TO lab;
ALTER ROLE lab SET search_path = customer, app;
