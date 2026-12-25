CREATE FULLTEXT INDEX entity_name_fulltext IF NOT EXISTS
FOR (e:Entity)
ON EACH [e.name];

CREATE INDEX entity_type_idx IF NOT EXISTS
FOR (e:Entity)
ON (e.type);

CREATE INDEX relation_type_idx IF NOT EXISTS
FOR (r:Relation)
ON (r.type);