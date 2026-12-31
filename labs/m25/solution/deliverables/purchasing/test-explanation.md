# Explanation of the failing test

## What failed
test_four_orders_are_expedited failed on assert 30 == 4: the reader found 30 expedited orders and the ERP's own data has 4. The rush list test failed for the same reason, with a list of 30 against a list of 4.

## Why it failed
The ERP's answer now writes expedited as the text "Y" or "N" instead of true and false. The reader called bool() on the field, and any non-empty text is true, so "N" became True and every order looked expedited.

## The fix
I changed the reader to compare the value: "Y" is true, "N" is false, a real true or false still works, and anything else is refused with a message that shows the value.

## How I know
I wrote a test of my own first, on the first order of the new answer, and saw it fail with assert True is False. After the fix it passes with the six shipped tests, and the test of the old answer with true and false still passes.
