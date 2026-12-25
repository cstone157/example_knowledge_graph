CREATE CONSTRAINT file_id_unique IF NOT EXISTS
FOR (f:File)
REQUIRE f.id IS UNIQUE;

CREATE CONSTRAINT entity_name_type_unique IF NOT EXISTS
FOR (e:Entity)
REQUIRE (e.name, e.type) IS UNIQUE;