-- Work collection for the multi-level BOM explosion in PKG_MRP
CREATE OR REPLACE TYPE t_bom_node AS OBJECT (
    order_id     NUMBER(10),
    plant_code   VARCHAR2(3),
    need_week    DATE,
    part_no      VARCHAR2(24),
    part_type    VARCHAR2(8),
    bom_level    NUMBER(3),
    ext_qty      NUMBER(20,8)
);
/
CREATE OR REPLACE TYPE t_bom_node_tab AS TABLE OF t_bom_node;
/
