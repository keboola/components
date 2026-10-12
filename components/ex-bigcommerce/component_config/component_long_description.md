This extractor downloads data about brands, customers, orders and products in your [BigCommerce](https://www.bigcommerce.com/) store.

### Prerequisites
You must create a V2/V3 API access token with read-only OAuth scope and find your API path. Both can be accomplished by following [this guide](https://support.bigcommerce.com/s/article/Store-API-Accounts?language=en_US#creating).

### Supported endpoints
- `v2/orders` and `v2/orders/{order_id}/products`
- `v3/customers`
- `v3/catalog/brands`
- `v3/catalog/products`

If you need more endpoints, please submit [a feature request](https://keboola.atlassian.net/servicedesk/customer/portal/3/group/4/create/41)
