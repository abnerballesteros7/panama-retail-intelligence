BEGIN;

SELECT plan(23);

SELECT ok(to_regclass('public.idx_ftd_branch') IS NOT NULL, 'Dispatch branch foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftd_org_customer') IS NOT NULL, 'Dispatch organization/customer foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftd_org_lot') IS NOT NULL, 'Dispatch organization/lot foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftlm_branch') IS NOT NULL, 'Lot movement branch foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftl_branch') IS NOT NULL, 'Lot branch foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftl_org_item') IS NOT NULL, 'Lot organization/item foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftl_org_supplier') IS NOT NULL, 'Lot organization/supplier foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftpi_org') IS NOT NULL, 'Production input organization foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftpi_org_lot') IS NOT NULL, 'Production input organization/lot foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftpi_org_order') IS NOT NULL, 'Production input organization/order foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftpo_branch') IS NOT NULL, 'Production order branch foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftpo_org_output') IS NOT NULL, 'Production order organization/output lot foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftpo_org_recipe') IS NOT NULL, 'Production order organization/recipe foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftqe_org') IS NOT NULL, 'Quality event organization foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftqe_org_lot') IS NOT NULL, 'Quality event organization/lot foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftrl_org_input') IS NOT NULL, 'Recipe line organization/input item foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftr_org_output') IS NOT NULL, 'Recipe organization/output item foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftsle_actor') IS NOT NULL, 'Shelf-life event actor foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftsl_approved') IS NOT NULL, 'Shelf-life approval foreign key is indexed');
SELECT ok(to_regclass('public.idx_ftso_branch') IS NOT NULL, 'Storage observation branch foreign key is indexed');
SELECT ok(to_regclass('public.idx_oma_actor') IS NOT NULL, 'Organization module audit actor foreign key is indexed');
SELECT ok(to_regclass('public.idx_om_updated_by') IS NOT NULL, 'Organization module updater foreign key is indexed');
SELECT ok(to_regclass('public.idx_org_deleted_by') IS NOT NULL, 'Organization deletion actor foreign key is indexed');

SELECT * FROM finish();
ROLLBACK;
