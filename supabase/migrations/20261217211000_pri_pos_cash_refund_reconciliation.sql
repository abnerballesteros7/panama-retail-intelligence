-- Track cash refunds against an open POS shift so cash reconciliation is net of refunds.
ALTER TABLE public.pos_sale_refund_payments
  ADD COLUMN IF NOT EXISTS shift_id bigint;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname='pos_sale_refund_payments_shift_branch_fk'
      AND conrelid='public.pos_sale_refund_payments'::regclass
  ) THEN
    ALTER TABLE public.pos_sale_refund_payments
      ADD CONSTRAINT pos_sale_refund_payments_shift_branch_fk
      FOREIGN KEY (supermarket_id,shift_id)
      REFERENCES public.pos_cash_shifts(supermarket_id,id)
      ON DELETE RESTRICT;
  END IF;
END $$;

CREATE INDEX IF NOT EXISTS idx_pos_sale_refund_payments_shift_cash
  ON public.pos_sale_refund_payments(supermarket_id,shift_id)
  WHERE payment_method='cash';

CREATE OR REPLACE FUNCTION private.pri_refund_pos_sale_impl(p_supermarket_id bigint, p_sale_id bigint, p_external_id text, p_reason text, p_items jsonb, p_refund_payments jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
DECLARE
 v_sale public.sales%ROWTYPE;
 v_refund_id bigint;
 v_total numeric(14,2):=0;
 v_payment_total numeric(14,2):=0;
 v_existing_id bigint;
 v_existing_payload jsonb;
 v_requested_payload jsonb;
 v_line record;
 v_sold_qty numeric;
 v_previously_refunded numeric;
 v_unit_refund numeric(14,2);
 v_line_total numeric(14,2);
 v_new_status text;
BEGIN
 IF auth.uid() IS NULL THEN RAISE EXCEPTION 'Authentication required' USING ERRCODE='28000'; END IF;
 IF p_supermarket_id IS NULL OR NOT private.can_access_supermarket(p_supermarket_id)
    OR NOT private.has_permission(p_supermarket_id,'sales.update') THEN
   RAISE EXCEPTION 'Not authorized to refund sales for this branch' USING ERRCODE='42501';
 END IF;
 IF p_external_id IS NULL OR length(btrim(p_external_id)) NOT BETWEEN 1 AND 160
    OR p_reason IS NULL OR length(btrim(p_reason)) NOT BETWEEN 3 AND 500
    OR p_items IS NULL OR jsonb_typeof(p_items)<>'array'
    OR jsonb_array_length(p_items)=0 OR jsonb_array_length(p_items)>500
    OR p_refund_payments IS NULL OR jsonb_typeof(p_refund_payments)<>'array'
    OR jsonb_array_length(p_refund_payments)=0 OR jsonb_array_length(p_refund_payments)>10 THEN
   RAISE EXCEPTION 'Invalid refund request' USING ERRCODE='22023';
 END IF;

 SELECT * INTO v_sale FROM public.sales
 WHERE id=p_sale_id AND supermarket_id=p_supermarket_id
 FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Sale not found for this branch' USING ERRCODE='P0002'; END IF;
 IF v_sale.status='voided' OR v_sale.status='refunded' THEN
   RAISE EXCEPTION 'Sale is voided or already fully refunded' USING ERRCODE='55000';
 END IF;

 SELECT id INTO v_existing_id FROM public.pos_sale_refunds
 WHERE supermarket_id=p_supermarket_id AND external_id=btrim(p_external_id);
 IF v_existing_id IS NOT NULL THEN
   SELECT coalesce(jsonb_agg(jsonb_build_object('sale_item_id',sale_item_id,'quantity',quantity)
     ORDER BY sale_item_id),'[]'::jsonb) INTO v_existing_payload
   FROM public.pos_sale_refund_items WHERE refund_id=v_existing_id;
   SELECT coalesce(jsonb_agg(jsonb_build_object('payment_method',payment_method,'amount',amount,
     'payment_reference',payment_reference,'idempotency_key',idempotency_key,'shift_id',shift_id)
     ORDER BY idempotency_key),'[]'::jsonb) INTO v_requested_payload
   FROM public.pos_sale_refund_payments WHERE refund_id=v_existing_id;
   IF v_existing_payload IS DISTINCT FROM (
     SELECT coalesce(jsonb_agg(jsonb_build_object('sale_item_id',x.sale_item_id,'quantity',x.quantity)
       ORDER BY x.sale_item_id),'[]'::jsonb)
     FROM jsonb_to_recordset(p_items) AS x(sale_item_id bigint,quantity numeric)
   ) THEN
     RAISE EXCEPTION 'Refund external ID already exists with different items' USING ERRCODE='23505';
   END IF;
   IF v_requested_payload IS DISTINCT FROM (
     SELECT coalesce(jsonb_agg(jsonb_build_object('payment_method',x.payment_method,'amount',round(x.amount,2),
       'payment_reference',x.payment_reference,'idempotency_key',btrim(x.idempotency_key),'shift_id',x.shift_id)
       ORDER BY btrim(x.idempotency_key)),'[]'::jsonb)
     FROM jsonb_to_recordset(p_refund_payments)
       AS x(payment_method text,amount numeric,payment_reference text,idempotency_key text,shift_id bigint)
   ) THEN
     RAISE EXCEPTION 'Refund external ID already exists with different payments' USING ERRCODE='23505';
   END IF;
   RETURN jsonb_build_object('refund_id',v_existing_id,'duplicate',true);
 END IF;

 IF EXISTS (
   SELECT 1 FROM jsonb_to_recordset(p_items) AS x(sale_item_id bigint,quantity numeric)
   WHERE x.sale_item_id IS NULL OR x.quantity IS NULL OR x.quantity<=0
 ) OR EXISTS (
   SELECT sale_item_id FROM jsonb_to_recordset(p_items) AS x(sale_item_id bigint,quantity numeric)
   GROUP BY sale_item_id HAVING count(*)>1
 ) THEN
   RAISE EXCEPTION 'Invalid or duplicate refund item lines' USING ERRCODE='22023';
 END IF;

 FOR v_line IN
   SELECT x.sale_item_id,x.quantity,si.product_id,si.quantity AS sold_quantity,
          si.unit_price,si.discount
   FROM jsonb_to_recordset(p_items) AS x(sale_item_id bigint,quantity numeric)
   JOIN public.sale_items si ON si.id=x.sale_item_id AND si.sale_id=p_sale_id
      AND si.supermarket_id=p_supermarket_id
   ORDER BY si.product_id,si.id
   FOR UPDATE OF si
 LOOP
   SELECT coalesce(sum(ri.quantity),0) INTO v_previously_refunded
   FROM public.pos_sale_refund_items ri
   JOIN public.pos_sale_refunds rh ON rh.id=ri.refund_id
   WHERE ri.sale_item_id=v_line.sale_item_id AND rh.status='completed';
   IF v_line.quantity > v_line.sold_quantity-v_previously_refunded THEN
     RAISE EXCEPTION 'Refund quantity exceeds remaining sold quantity for sale item %',v_line.sale_item_id
       USING ERRCODE='22023';
   END IF;
   v_unit_refund := round(v_line.unit_price-(v_line.discount/v_line.sold_quantity),2);
   v_line_total := round(v_unit_refund*v_line.quantity,2);
   v_total := v_total+v_line_total;
 END LOOP;

 IF (SELECT count(*) FROM jsonb_to_recordset(p_items) AS x(sale_item_id bigint,quantity numeric))
    <> (SELECT count(*) FROM public.sale_items si
        JOIN jsonb_to_recordset(p_items) AS x(sale_item_id bigint,quantity numeric)
          ON x.sale_item_id=si.id
        WHERE si.sale_id=p_sale_id AND si.supermarket_id=p_supermarket_id) THEN
   RAISE EXCEPTION 'One or more sale items do not belong to this sale' USING ERRCODE='23503';
 END IF;
 IF v_total<=0 THEN RAISE EXCEPTION 'Refund total must be greater than zero' USING ERRCODE='22023'; END IF;

 SELECT sum(x.amount) INTO v_payment_total
 FROM jsonb_to_recordset(p_refund_payments)
 AS x(payment_method text,amount numeric,payment_reference text,idempotency_key text,shift_id bigint);
 IF EXISTS (
   SELECT 1 FROM jsonb_to_recordset(p_refund_payments)
   AS x(payment_method text,amount numeric,payment_reference text,idempotency_key text,shift_id bigint)
   WHERE x.payment_method NOT IN ('cash','card','bank_transfer','mobile_wallet','other')
      OR x.amount IS NULL OR x.amount<=0 OR x.idempotency_key IS NULL
      OR length(btrim(x.idempotency_key)) NOT BETWEEN 1 AND 160
 ) OR (SELECT count(*) FROM jsonb_to_recordset(p_refund_payments)
   AS x(payment_method text,amount numeric,payment_reference text,idempotency_key text,shift_id bigint))
   <> jsonb_array_length(p_refund_payments) THEN
   RAISE EXCEPTION 'Invalid refund payment entries' USING ERRCODE='22023';
 END IF;
 IF EXISTS (
   SELECT 1 FROM jsonb_to_recordset(p_refund_payments)
   AS x(payment_method text,amount numeric,payment_reference text,idempotency_key text,shift_id bigint)
   WHERE (x.payment_method='cash' AND x.shift_id IS NULL)
      OR (x.shift_id IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM public.pos_cash_shifts sh
        WHERE sh.id=x.shift_id AND sh.supermarket_id=p_supermarket_id AND sh.status='open'
      ))
 ) THEN
   RAISE EXCEPTION 'Cash refunds require an open cash shift in this branch' USING ERRCODE='55000';
 END IF;
 IF round(v_payment_total,2)<>round(v_total,2) THEN
   RAISE EXCEPTION 'Refund payments must equal refund total' USING ERRCODE='22023';
 END IF;

 INSERT INTO public.pos_sale_refunds(supermarket_id,sale_id,external_id,reason,refunded_total,created_by)
 VALUES(p_supermarket_id,p_sale_id,btrim(p_external_id),btrim(p_reason),round(v_total,2),auth.uid())
 RETURNING id INTO v_refund_id;

 FOR v_line IN
   SELECT x.sale_item_id,x.quantity,si.product_id,si.quantity AS sold_quantity,
          si.unit_price,si.discount
   FROM jsonb_to_recordset(p_items) AS x(sale_item_id bigint,quantity numeric)
   JOIN public.sale_items si ON si.id=x.sale_item_id AND si.sale_id=p_sale_id
      AND si.supermarket_id=p_supermarket_id
   ORDER BY si.product_id,si.id
 LOOP
   v_unit_refund := round(v_line.unit_price-(v_line.discount/v_line.sold_quantity),2);
   v_line_total := round(v_unit_refund*v_line.quantity,2);
   INSERT INTO public.pos_sale_refund_items
     (supermarket_id,refund_id,sale_item_id,product_id,quantity,unit_refund_amount,line_refund_total)
   VALUES(p_supermarket_id,v_refund_id,v_line.sale_item_id,v_line.product_id,
          v_line.quantity,v_unit_refund,v_line_total);

   INSERT INTO public.inventory_movements
     (supermarket_id,product_id,movement_type,quantity_delta,reason,reference,created_by)
   VALUES(p_supermarket_id,v_line.product_id,'entry',v_line.quantity,
          'Reingreso por devolución POS','POS-REFUND:'||v_refund_id,auth.uid());
 END LOOP;

 INSERT INTO public.pos_sale_refund_payments
   (supermarket_id,refund_id,shift_id,payment_method,amount,payment_reference,idempotency_key,created_by)
 SELECT p_supermarket_id,v_refund_id,x.shift_id,x.payment_method,round(x.amount,2),
        x.payment_reference,btrim(x.idempotency_key),auth.uid()
 FROM jsonb_to_recordset(p_refund_payments)
 AS x(payment_method text,amount numeric,payment_reference text,idempotency_key text,shift_id bigint);

 SELECT CASE WHEN coalesce(sum(r.refunded_total),0)>=v_sale.total_amount THEN 'refunded'
             ELSE 'partially_refunded' END INTO v_new_status
 FROM public.pos_sale_refunds r
 WHERE r.sale_id=p_sale_id AND r.supermarket_id=p_supermarket_id;
 UPDATE public.sales SET status=v_new_status
 WHERE id=p_sale_id AND supermarket_id=p_supermarket_id;

 RETURN jsonb_build_object('refund_id',v_refund_id,'duplicate',false,
   'refunded_total',round(v_total,2),'sale_status',v_new_status);
END;
$function$

CREATE OR REPLACE FUNCTION private.pri_void_pos_sale_impl(p_supermarket_id bigint, p_sale_id bigint, p_external_id text, p_reason text, p_refund_payments jsonb)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
DECLARE
 v_sale public.sales%ROWTYPE;
 v_items jsonb;
 v_existing_id bigint;
 v_existing_items jsonb;
 v_expected_items jsonb;
 v_existing_payments jsonb;
 v_requested_payments jsonb;
 v_result jsonb;
 v_refund_id bigint;
BEGIN
 IF auth.uid() IS NULL THEN RAISE EXCEPTION 'Authentication required' USING ERRCODE='28000'; END IF;
 IF p_supermarket_id IS NULL OR NOT private.can_access_supermarket(p_supermarket_id)
    OR NOT private.has_permission(p_supermarket_id,'sales.update') THEN
   RAISE EXCEPTION 'Not authorized to void sales for this branch' USING ERRCODE='42501';
 END IF;
 IF p_external_id IS NULL OR length(btrim(p_external_id)) NOT BETWEEN 1 AND 140
    OR p_reason IS NULL OR length(btrim(p_reason)) NOT BETWEEN 3 AND 500
    OR p_refund_payments IS NULL OR jsonb_typeof(p_refund_payments)<>'array'
    OR jsonb_array_length(p_refund_payments)=0 OR jsonb_array_length(p_refund_payments)>10 THEN
   RAISE EXCEPTION 'Invalid void request' USING ERRCODE='22023';
 END IF;

 SELECT * INTO v_sale FROM public.sales
 WHERE id=p_sale_id AND supermarket_id=p_supermarket_id
 FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'Sale not found for this branch' USING ERRCODE='P0002'; END IF;

 SELECT id INTO v_existing_id FROM public.pos_sale_refunds
 WHERE supermarket_id=p_supermarket_id AND external_id='VOID:'||btrim(p_external_id);
 IF v_existing_id IS NOT NULL THEN
   SELECT coalesce(jsonb_agg(jsonb_build_object('sale_item_id',sale_item_id,'quantity',quantity)
      ORDER BY sale_item_id),'[]'::jsonb)
   INTO v_existing_items
   FROM public.pos_sale_refund_items WHERE refund_id=v_existing_id;
   SELECT coalesce(jsonb_agg(jsonb_build_object('sale_item_id',id,'quantity',quantity)
      ORDER BY id),'[]'::jsonb)
   INTO v_expected_items
   FROM public.sale_items WHERE sale_id=p_sale_id AND supermarket_id=p_supermarket_id;
   SELECT coalesce(jsonb_agg(jsonb_build_object('payment_method',payment_method,'amount',amount,
      'payment_reference',payment_reference,'idempotency_key',idempotency_key,'shift_id',shift_id)
      ORDER BY idempotency_key),'[]'::jsonb)
   INTO v_existing_payments
   FROM public.pos_sale_refund_payments WHERE refund_id=v_existing_id;
   SELECT coalesce(jsonb_agg(jsonb_build_object('payment_method',x.payment_method,'amount',round(x.amount,2),
      'payment_reference',x.payment_reference,'idempotency_key',btrim(x.idempotency_key),'shift_id',x.shift_id)
      ORDER BY btrim(x.idempotency_key)),'[]'::jsonb)
   INTO v_requested_payments
   FROM jsonb_to_recordset(p_refund_payments)
      AS x(payment_method text,amount numeric,payment_reference text,idempotency_key text,shift_id bigint);
   IF v_existing_items IS DISTINCT FROM v_expected_items
      OR v_existing_payments IS DISTINCT FROM v_requested_payments THEN
     RAISE EXCEPTION 'Void external ID already exists with different data' USING ERRCODE='23505';
   END IF;
   RETURN jsonb_build_object('sale_id',p_sale_id,'refund_id',v_existing_id,
      'duplicate',true,'sale_status','voided');
 END IF;

 IF v_sale.status<>'completed'
    OR EXISTS (SELECT 1 FROM public.pos_sale_refunds
       WHERE sale_id=p_sale_id AND supermarket_id=p_supermarket_id) THEN
   RAISE EXCEPTION 'Only a sale without previous refunds can be voided' USING ERRCODE='55000';
 END IF;

 SELECT coalesce(jsonb_agg(jsonb_build_object('sale_item_id',si.id,'quantity',si.quantity)
    ORDER BY si.id),'[]'::jsonb)
 INTO v_items
 FROM public.sale_items si
 WHERE si.sale_id=p_sale_id AND si.supermarket_id=p_supermarket_id;
 IF jsonb_array_length(v_items)=0 THEN
   RAISE EXCEPTION 'Sale has no item lines to reverse' USING ERRCODE='55000';
 END IF;

 v_result := private.pri_refund_pos_sale_impl(
   p_supermarket_id,p_sale_id,'VOID:'||btrim(p_external_id),p_reason,v_items,p_refund_payments
 );
 v_refund_id := (v_result->>'refund_id')::bigint;
 UPDATE public.sales SET status='voided'
 WHERE id=p_sale_id AND supermarket_id=p_supermarket_id;

 RETURN jsonb_build_object('sale_id',p_sale_id,'refund_id',v_refund_id,
   'duplicate',false,'sale_status','voided','refunded_total',v_result->'refunded_total');
END;
$function$

CREATE OR REPLACE FUNCTION private.pri_close_pos_shift_impl(p_supermarket_id bigint, p_shift_id bigint, p_counted_cash numeric, p_closing_note text DEFAULT NULL::text)
 RETURNS jsonb
 LANGUAGE plpgsql
 SECURITY DEFINER
 SET search_path TO ''
AS $function$
DECLARE
  v_shift public.pos_cash_shifts%ROWTYPE;
  v_expected numeric(14,2);
  v_difference numeric(14,2);
BEGIN
  IF auth.uid() IS NULL THEN RAISE EXCEPTION 'Authentication required' USING ERRCODE='28000'; END IF;
  IF p_supermarket_id IS NULL OR p_shift_id IS NULL
     OR NOT private.can_access_supermarket(p_supermarket_id)
     OR NOT private.has_permission(p_supermarket_id,'sales.update') THEN
    RAISE EXCEPTION 'Not authorized to close POS shifts' USING ERRCODE='42501';
  END IF;
  IF p_counted_cash IS NULL OR p_counted_cash < 0 THEN
    RAISE EXCEPTION 'Counted cash must be zero or greater' USING ERRCODE='22023';
  END IF;
  SELECT * INTO v_shift
  FROM public.pos_cash_shifts
  WHERE id=p_shift_id AND supermarket_id=p_supermarket_id
  FOR UPDATE;
  IF NOT FOUND THEN RAISE EXCEPTION 'POS shift not found' USING ERRCODE='P0002'; END IF;
  IF v_shift.status <> 'open' THEN RAISE EXCEPTION 'POS shift is already closed' USING ERRCODE='55000'; END IF;

  SELECT round(
    v_shift.opening_float
    + coalesce((
      SELECT sum(sp.amount) FROM public.sale_payments sp
      WHERE sp.supermarket_id=p_supermarket_id
        AND sp.shift_id=p_shift_id AND sp.payment_method='cash'
    ),0)
    - coalesce((
      SELECT sum(rp.amount) FROM public.pos_sale_refund_payments rp
      WHERE rp.supermarket_id=p_supermarket_id
        AND rp.shift_id=p_shift_id AND rp.payment_method='cash'
    ),0),2)
    INTO v_expected;
  v_difference := round(p_counted_cash-v_expected,2);

  UPDATE public.pos_cash_shifts
  SET status='closed', closed_by=auth.uid(), closed_at=now(),
      expected_cash=v_expected, counted_cash=p_counted_cash,
      cash_difference=v_difference, closing_note=p_closing_note
  WHERE id=p_shift_id AND supermarket_id=p_supermarket_id;

  RETURN jsonb_build_object(
    'shift_id',p_shift_id,'status','closed',
    'expected_cash',v_expected,'counted_cash',p_counted_cash,
    'cash_difference',v_difference
  );
END;
$function$

