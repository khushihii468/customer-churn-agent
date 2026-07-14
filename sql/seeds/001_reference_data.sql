INSERT INTO categories (category_name)
VALUES
    ('Electronics'),
    ('Fashion'),
    ('Home'),
    ('Beauty'),
    ('Sports')
ON CONFLICT (category_name) DO NOTHING;

INSERT INTO event_types (event_name)
VALUES
    ('page_view'),
    ('search'),
    ('product_view'),
    ('add_to_cart'),
    ('remove_from_cart'),
    ('wishlist_add'),
    ('checkout_start'),
    ('coupon_apply')
ON CONFLICT (event_name) DO NOTHING;
