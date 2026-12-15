BEGIN;

SELECT plan(4);

SELECT ok(
  'contact@example.com' ~* '^[A-Z0-9._%+-]+@[A-Z0-9.-]+[.][A-Z]{2,}$',
  'accepts a standard contact email'
);

SELECT ok(
  'ventas+pri@empresa.com.pa' ~* '^[A-Z0-9._%+-]+@[A-Z0-9.-]+[.][A-Z]{2,}$',
  'accepts plus aliases and multi-label domains'
);

SELECT ok(
  NOT ('contact@example' ~* '^[A-Z0-9._%+-]+@[A-Z0-9.-]+[.][A-Z]{2,}$'),
  'rejects an address without a dotted domain'
);

SELECT ok(
  NOT ('contact @example.com' ~* '^[A-Z0-9._%+-]+@[A-Z0-9.-]+[.][A-Z]{2,}$'),
  'rejects whitespace in the address'
);

SELECT * FROM finish();

ROLLBACK;
