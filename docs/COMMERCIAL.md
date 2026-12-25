# Prototype commercial policy · inr-cash-v1

These rules define a synthetic INR cash-budget model. They are not Indian tax advice or general accounting rules. Confirm the commercial basis with each supplier before use.

1. Quote prices are INR per pack. Accept decimal strings or integer rupees and at most two fractional digits. Persist supplier inputs as NUMERIC, convert amounts to integer paise and percentage rates to basis points without rounding. Budget and all planning API amounts are integer paise.
2. Multiply the quoted pack price by whole packs. Apply one percentage discount on that extended amount. Round the discount half up to one paisa. No stacking or early-payment assumptions.
3. GST-exclusive lines add GST on the discounted amount. Inclusive lines extract GST as discounted amount × rate / (100 + rate) with rates in percent. Round each line tax half up once. No input credits. The taxable amount plus GST equals goods payable.
4. One quotation per selected supplier. Its minimum order value applies to discounted goods including GST before fees. Freight and fixed handling are final cash charges paid once per supplier. No further tax or discount on fees. No unsupported duties or fees. Require explicit zero where none apply.
5. Allocate each fee across lines proportional to goods payable via largest remainder, ties by line ID. For zero-value orders use equal weights. Report allocated landed cost per base unit to eight decimal places for display only. Neither displayed unit prices nor allocations drive the budget.
6. Whole packs only. Normalize kg to grams and litres to millilitres exactly. Pieces must be whole. MOQ and available packs apply per offer. A quotation must be valid on the planning day (inclusive dates), with calendar-day lead time fitting the inclusive delivery deadline. Validity governs placement, not arrival. Incoming inventory follows the current shortage policy.
7. Exclude unresolved products, unsupported quantities, unknown price treatment, rates, fees, supplier minimum, availability, MOQ, lead time or payment terms. Supply explicit commercial fields on new quotes. Legacy quotes remain readable but may require a new confirmed reference.

## Synthetic example

Two packs at ₹100 each with 10% discount and 5% exclusive GST yield ₹180 taxable plus ₹9 GST. Freight ₹10 and handling ₹0.50 give ₹199.50 payable. Two packs at ₹105 inclusive on the same terms yield the same payable amount.
