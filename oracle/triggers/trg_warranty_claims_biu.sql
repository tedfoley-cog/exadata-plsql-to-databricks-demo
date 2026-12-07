CREATE OR REPLACE TRIGGER trg_warranty_claims_biu
BEFORE INSERT OR UPDATE ON warranty_claims
FOR EACH ROW
BEGIN
    IF INSERTING THEN
        :new.claim_id := NVL(:new.claim_id, seq_claim_id.NEXTVAL);
    END IF;
    -- Dealer portal allows blank / free-text dealer codes. Blank means "the selling dealer".
    :new.dealer_code := UPPER(TRIM(:new.dealer_code));
    IF :new.dealer_code IS NULL THEN
        SELECT selling_dealer INTO :new.dealer_code FROM vehicles WHERE vin = :new.vin;
    END IF;
END;
/
