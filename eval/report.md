# Text-to-SQL evaluation

- model: `gemini-flash-lite-latest`
- database: `sqlite:///database/ecommerce.db`
- questions: 20
- **execution accuracy: 17/20 (85.0%)**

| # | passed | attempts | question |
| --- | --- | --- | --- |
| 1 | yes | 1 | أسماء العملاء وإيميلاتهم اللي من مصر |
| 2 | yes | 1 | إجمالي مبيعات كل عميل (بدون الطلبات الملغية) مرتب من الأكبر للأصغر |
| 3 | yes | 1 | الكمية المباعة لكل منتج (بدون الطلبات الملغية) مرتبة من الأكبر |
| 4 | yes | 1 | نسبة مبيعات كل فئة من إجمالي المبيعات (بدون الطلبات الملغية) |
| 5 | yes | 1 | أرباح نوفمبر ٢٠٢٦ (بدون الطلبات الملغية) |
| 6 | yes | 1 | Revenue and profit in November 2026, excluding cancelled orders |
| 7 | yes | 1 | عدد الطلبات لكل حالة |
| 8 | yes | 1 | عدد العملاء في كل مدينة |
| 9 | yes | 1 | متوسط قيمة الطلب للطلبات اللي مش ملغية |
| 10 | yes | 1 | الربح لكل عميل (بدون الطلبات الملغية) مرتب من الأكبر للأصغر |
| 11 | yes | 1 | Monthly revenue in 2026, excluding cancelled orders |
| 12 | no | 1 | المنتجات اللي مخزونها أقل من ٢٠ |
| 13 | no | 1 | نسبة الطلبات الملغية من إجمالي الطلبات |
| 14 | yes | 1 | Top category by revenue, excluding cancelled orders |
| 15 | yes | 1 | مبيعات كل شهر للعملاء اللي من مصر (بدون الطلبات الملغية) |
| 16 | yes | 1 | Average order value for customers from Egypt vs Saudi Arabia, excluding cancelled orders |
| 17 | no | 1 | المنتجات اللي عمرها ما اتباعت |
| 18 | yes | 1 | Revenue between 2026-12-01 and 2026-12-14, excluding cancelled orders |
| 19 | yes | 1 | إجمالي الكمية المباعة لكل فئة (بدون الطلبات الملغية) |
| 20 | yes | 1 | Customer count by country, highest first |

## Failures

### 12. المنتجات اللي مخزونها أقل من ٢٠
- generated SQL:

```sql
SELECT product_name AS "المنتجات" FROM products WHERE stock_quantity < 20 LIMIT 500
```

### 13. نسبة الطلبات الملغية من إجمالي الطلبات
- generated SQL:

```sql
SELECT CAST(SUM(CASE WHEN status = 'Cancelled' THEN 1 ELSE 0 END) AS REAL) / COUNT(*) AS نسبة_الطلبات_الملغية FROM orders LIMIT 500
```

### 17. المنتجات اللي عمرها ما اتباعت
- generated SQL:

```sql
SELECT p.product_name, p.category, p.price FROM products AS p WHERE NOT p.product_id IN (SELECT DISTINCT product_id FROM order_items) LIMIT 500
```


_generated 2026-12-16T09:50:21_
