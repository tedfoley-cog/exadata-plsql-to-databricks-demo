CREATE OR REPLACE PACKAGE pkg_mrp AS
    -- Gross requirements for the next three weeks of PLANNED/RELEASED orders.
    -- BOM is exploded as of each order's SCHED_START (engineering-change effectivity, EFF_TO exclusive).
    -- PHANTOM assemblies are blown through and never reported; scrap compounds per level.
    c_horizon_days CONSTANT PLS_INTEGER := 21;
    c_max_levels   CONSTANT PLS_INTEGER := 15;

    PROCEDURE explode_requirements(p_run_date DATE);
END pkg_mrp;
/
CREATE OR REPLACE PACKAGE BODY pkg_mrp AS
    PROCEDURE explode_node(p_order_id   NUMBER,
                           p_plant      VARCHAR2,
                           p_week       DATE,
                           p_part_no    VARCHAR2,
                           p_qty        NUMBER,
                           p_level      PLS_INTEGER,
                           p_as_of      DATE,
                           p_nodes      IN OUT NOCOPY t_bom_node_tab) IS
        l_qty NUMBER;
    BEGIN
        IF p_level > c_max_levels THEN
            RAISE_APPLICATION_ERROR(-20031, 'BOM loop or depth > ' || c_max_levels || ' below ' || p_part_no);
        END IF;
        FOR r IN (SELECT b.child_part_no, b.qty_per, b.scrap_pct, p.part_type
                    FROM bom_lines b
                    JOIN parts p ON p.part_no = b.child_part_no
                   WHERE b.parent_part_no = p_part_no
                     AND b.eff_from <= p_as_of
                     AND (b.eff_to IS NULL OR b.eff_to > p_as_of)
                   ORDER BY b.child_part_no)
        LOOP
            l_qty := p_qty * r.qty_per * (1 + r.scrap_pct / 100);
            IF r.part_type <> 'PHANTOM' THEN
                p_nodes.EXTEND;
                p_nodes(p_nodes.LAST) := t_bom_node(p_order_id, p_plant, p_week, r.child_part_no, r.part_type, p_level, l_qty);
            END IF;
            IF r.part_type IN ('MAKE', 'PHANTOM') THEN
                explode_node(p_order_id, p_plant, p_week, r.child_part_no, l_qty, p_level + 1, p_as_of, p_nodes);
            END IF;
        END LOOP;
    END explode_node;

    PROCEDURE explode_requirements(p_run_date DATE) IS
        TYPE t_order_tab IS TABLE OF production_orders%ROWTYPE;
        l_orders t_order_tab;
        l_nodes  t_bom_node_tab := t_bom_node_tab();
        l_top    vehicle_models.top_part_no%TYPE;
    BEGIN
        SELECT * BULK COLLECT INTO l_orders
          FROM production_orders
         WHERE status IN ('PLANNED', 'RELEASED')
           AND sched_start >= TRUNC(p_run_date)
           AND sched_start <  TRUNC(p_run_date) + c_horizon_days
         ORDER BY order_id;

        FOR i IN 1 .. l_orders.COUNT LOOP
            SELECT top_part_no INTO l_top FROM vehicle_models WHERE model_code = l_orders(i).model_code;
            explode_node(l_orders(i).order_id, l_orders(i).plant_code, TRUNC(l_orders(i).sched_start, 'IW'),
                         l_top, l_orders(i).planned_qty, 1, l_orders(i).sched_start, l_nodes);
        END LOOP;

        DELETE FROM material_requirements WHERE run_date = TRUNC(p_run_date);
        INSERT INTO material_requirements (run_date, plant_code, need_week, part_no, part_type, gross_qty, order_cnt)
        SELECT TRUNC(p_run_date), n.plant_code, n.need_week, n.part_no, n.part_type,
               ROUND(SUM(n.ext_qty), 4), COUNT(DISTINCT n.order_id)
          FROM TABLE(l_nodes) n
         GROUP BY n.plant_code, n.need_week, n.part_no, n.part_type;
    END explode_requirements;
END pkg_mrp;
/
