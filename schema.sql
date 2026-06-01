PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS dictionaries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    table_name TEXT NOT NULL UNIQUE,
    default_sort_field TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS dictionary_fields (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dictionary_id INTEGER NOT NULL REFERENCES dictionaries(id) ON DELETE CASCADE,
    field_key TEXT NOT NULL,
    column_name TEXT NOT NULL,
    title TEXT NOT NULL,
    data_type TEXT NOT NULL,
    input_type TEXT NOT NULL,
    required INTEGER NOT NULL DEFAULT 1 CHECK (required IN (0, 1)),
    show_in_list INTEGER NOT NULL DEFAULT 1 CHECK (show_in_list IN (0, 1)),
    form_order INTEGER NOT NULL,
    help_text TEXT NOT NULL DEFAULT '',
    decimal_places INTEGER,
    reference_dictionary_slug TEXT,
    reference_label_field_key TEXT,
    reference_hint_field_key TEXT,
    UNIQUE (dictionary_id, field_key),
    UNIQUE (dictionary_id, column_name)
);

CREATE TABLE IF NOT EXISTS dictionary_record_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    dictionary_slug TEXT NOT NULL,
    record_id INTEGER NOT NULL,
    action TEXT NOT NULL,
    changed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    before_payload TEXT,
    after_payload TEXT
);

CREATE TABLE IF NOT EXISTS dictionary_coffee_roasters (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    country TEXT NOT NULL,
    opened_on TEXT NOT NULL CHECK (length(opened_on) = 10),
    baristas_count INTEGER NOT NULL CHECK (baristas_count >= 0),
    cupping_score NUMERIC NOT NULL CHECK (cupping_score >= 0),
    notes TEXT NOT NULL,
    is_deleted INTEGER NOT NULL DEFAULT 0 CHECK (is_deleted IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at TEXT
);

CREATE TABLE IF NOT EXISTS dictionary_coffee_lots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    roaster_id INTEGER REFERENCES dictionary_coffee_roasters(id) ON UPDATE CASCADE ON DELETE SET NULL,
    arrival_date TEXT NOT NULL CHECK (length(arrival_date) = 10),
    bags_count INTEGER NOT NULL CHECK (bags_count >= 0),
    price_per_kg NUMERIC NOT NULL CHECK (price_per_kg >= 0),
    description TEXT NOT NULL,
    is_deleted INTEGER NOT NULL DEFAULT 0 CHECK (is_deleted IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deleted_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_dictionary_coffee_roasters_active
    ON dictionary_coffee_roasters(is_deleted, name, country);

CREATE INDEX IF NOT EXISTS idx_dictionary_coffee_lots_active
    ON dictionary_coffee_lots(is_deleted, name, arrival_date);

CREATE INDEX IF NOT EXISTS idx_dictionary_coffee_lots_roaster
    ON dictionary_coffee_lots(roaster_id);

INSERT OR IGNORE INTO dictionaries (slug, title, description, table_name, default_sort_field)
VALUES
    (
        'coffee_roasters',
        'Обжарщики кофе',
        'Справочник обжарщиков: текстовые поля, дата открытия, целочисленное количество бариста, дробный каппинговый балл и многострочные заметки.',
        'dictionary_coffee_roasters',
        'name'
    ),
    (
        'coffee_lots',
        'Лоты зерна',
        'Справочник кофейных лотов. Поле "Обжарщик" выбирается из другого справочника и в интерфейсе хранит именно id записи, а не её название.',
        'dictionary_coffee_lots',
        'name'
    );

INSERT OR IGNORE INTO dictionary_fields (
    dictionary_id,
    field_key,
    column_name,
    title,
    data_type,
    input_type,
    required,
    show_in_list,
    form_order,
    help_text,
    decimal_places,
    reference_dictionary_slug,
    reference_label_field_key,
    reference_hint_field_key
)
SELECT id, 'name', 'name', 'Название обжарщика', 'text', 'text', 1, 1, 1,
       'Однострочное текстовое поле.', NULL, NULL, NULL, NULL
FROM dictionaries
WHERE slug = 'coffee_roasters';

INSERT OR IGNORE INTO dictionary_fields (
    dictionary_id,
    field_key,
    column_name,
    title,
    data_type,
    input_type,
    required,
    show_in_list,
    form_order,
    help_text,
    decimal_places,
    reference_dictionary_slug,
    reference_label_field_key,
    reference_hint_field_key
)
SELECT id, 'country', 'country', 'Страна', 'text', 'text', 1, 1, 2,
       'Однострочное текстовое поле.', NULL, NULL, NULL, NULL
FROM dictionaries
WHERE slug = 'coffee_roasters';

INSERT OR IGNORE INTO dictionary_fields (
    dictionary_id,
    field_key,
    column_name,
    title,
    data_type,
    input_type,
    required,
    show_in_list,
    form_order,
    help_text,
    decimal_places,
    reference_dictionary_slug,
    reference_label_field_key,
    reference_hint_field_key
)
SELECT id, 'opened_on', 'opened_on', 'Дата открытия', 'date', 'date', 1, 1, 3,
       'Календарь не позволяет ввести невозможную дату.', NULL, NULL, NULL, NULL
FROM dictionaries
WHERE slug = 'coffee_roasters';

INSERT OR IGNORE INTO dictionary_fields (
    dictionary_id,
    field_key,
    column_name,
    title,
    data_type,
    input_type,
    required,
    show_in_list,
    form_order,
    help_text,
    decimal_places,
    reference_dictionary_slug,
    reference_label_field_key,
    reference_hint_field_key
)
SELECT id, 'baristas_count', 'baristas_count', 'Бариста в команде', 'integer', 'integer', 1, 1, 4,
       'Целое число.', NULL, NULL, NULL, NULL
FROM dictionaries
WHERE slug = 'coffee_roasters';

INSERT OR IGNORE INTO dictionary_fields (
    dictionary_id,
    field_key,
    column_name,
    title,
    data_type,
    input_type,
    required,
    show_in_list,
    form_order,
    help_text,
    decimal_places,
    reference_dictionary_slug,
    reference_label_field_key,
    reference_hint_field_key
)
SELECT id, 'cupping_score', 'cupping_score', 'Каппинговый балл', 'decimal', 'decimal', 1, 1, 5,
       'Дробное число с фиксированной запятой.', 2, NULL, NULL, NULL
FROM dictionaries
WHERE slug = 'coffee_roasters';

INSERT OR IGNORE INTO dictionary_fields (
    dictionary_id,
    field_key,
    column_name,
    title,
    data_type,
    input_type,
    required,
    show_in_list,
    form_order,
    help_text,
    decimal_places,
    reference_dictionary_slug,
    reference_label_field_key,
    reference_hint_field_key
)
SELECT id, 'notes', 'notes', 'Заметки', 'text', 'textarea', 1, 1, 6,
       'Многострочное описание подхода к обжарке.', NULL, NULL, NULL, NULL
FROM dictionaries
WHERE slug = 'coffee_roasters';

INSERT OR IGNORE INTO dictionary_fields (
    dictionary_id,
    field_key,
    column_name,
    title,
    data_type,
    input_type,
    required,
    show_in_list,
    form_order,
    help_text,
    decimal_places,
    reference_dictionary_slug,
    reference_label_field_key,
    reference_hint_field_key
)
SELECT id, 'name', 'name', 'Название лота', 'text', 'text', 1, 1, 1,
       'Однострочное текстовое поле.', NULL, NULL, NULL, NULL
FROM dictionaries
WHERE slug = 'coffee_lots';

INSERT OR IGNORE INTO dictionary_fields (
    dictionary_id,
    field_key,
    column_name,
    title,
    data_type,
    input_type,
    required,
    show_in_list,
    form_order,
    help_text,
    decimal_places,
    reference_dictionary_slug,
    reference_label_field_key,
    reference_hint_field_key
)
SELECT id, 'roaster_id', 'roaster_id', 'Обжарщик', 'integer', 'select', 0, 1, 2,
       'Выпадающий список хранит id выбранной записи. У тестовых данных есть два обжарщика с одинаковым названием, поэтому выбор опирается не на имя, а на id.',
       NULL, 'coffee_roasters', 'name', 'country'
FROM dictionaries
WHERE slug = 'coffee_lots';

INSERT OR IGNORE INTO dictionary_fields (
    dictionary_id,
    field_key,
    column_name,
    title,
    data_type,
    input_type,
    required,
    show_in_list,
    form_order,
    help_text,
    decimal_places,
    reference_dictionary_slug,
    reference_label_field_key,
    reference_hint_field_key
)
SELECT id, 'arrival_date', 'arrival_date', 'Дата поступления', 'date', 'date', 1, 1, 3,
       'Календарь для выбора даты.', NULL, NULL, NULL, NULL
FROM dictionaries
WHERE slug = 'coffee_lots';

INSERT OR IGNORE INTO dictionary_fields (
    dictionary_id,
    field_key,
    column_name,
    title,
    data_type,
    input_type,
    required,
    show_in_list,
    form_order,
    help_text,
    decimal_places,
    reference_dictionary_slug,
    reference_label_field_key,
    reference_hint_field_key
)
SELECT id, 'bags_count', 'bags_count', 'Количество мешков', 'integer', 'integer', 1, 1, 4,
       'Целое число.', NULL, NULL, NULL, NULL
FROM dictionaries
WHERE slug = 'coffee_lots';

INSERT OR IGNORE INTO dictionary_fields (
    dictionary_id,
    field_key,
    column_name,
    title,
    data_type,
    input_type,
    required,
    show_in_list,
    form_order,
    help_text,
    decimal_places,
    reference_dictionary_slug,
    reference_label_field_key,
    reference_hint_field_key
)
SELECT id, 'price_per_kg', 'price_per_kg', 'Цена за кг', 'decimal', 'decimal', 1, 1, 5,
       'Дробное число с фиксированной запятой.', 2, NULL, NULL, NULL
FROM dictionaries
WHERE slug = 'coffee_lots';

INSERT OR IGNORE INTO dictionary_fields (
    dictionary_id,
    field_key,
    column_name,
    title,
    data_type,
    input_type,
    required,
    show_in_list,
    form_order,
    help_text,
    decimal_places,
    reference_dictionary_slug,
    reference_label_field_key,
    reference_hint_field_key
)
SELECT id, 'description', 'description', 'Описание лота', 'text', 'textarea', 1, 1, 6,
       'Многострочное описание вкуса и происхождения.', NULL, NULL, NULL, NULL
FROM dictionaries
WHERE slug = 'coffee_lots';

INSERT INTO dictionary_coffee_roasters (
    name,
    country,
    opened_on,
    baristas_count,
    cupping_score,
    notes
)
SELECT 'Солнечный круг', 'Эфиопия', '2015-03-18', 12, 88.40,
       'Работает с высокогорными лотами и светлой обжаркой для фильтра.'
WHERE NOT EXISTS (
    SELECT 1
    FROM dictionary_coffee_roasters
    WHERE name = 'Солнечный круг'
      AND country = 'Эфиопия'
      AND opened_on = '2015-03-18'
      AND is_deleted = 0
);

INSERT INTO dictionary_coffee_roasters (
    name,
    country,
    opened_on,
    baristas_count,
    cupping_score,
    notes
)
SELECT 'Солнечный круг', 'Колумбия', '2018-07-02', 9, 86.75,
       'Собирает сезонные смеси под эспрессо и прямые поставки от небольших кооперативов.'
WHERE NOT EXISTS (
    SELECT 1
    FROM dictionary_coffee_roasters
    WHERE name = 'Солнечный круг'
      AND country = 'Колумбия'
      AND opened_on = '2018-07-02'
      AND is_deleted = 0
);

INSERT INTO dictionary_coffee_roasters (
    name,
    country,
    opened_on,
    baristas_count,
    cupping_score,
    notes
)
SELECT 'Полярная смена', 'Руанда', '2021-11-10', 6, 87.20,
       'Небольшое производство с акцентом на сладкие дескрипторы и среднюю обжарку.'
WHERE NOT EXISTS (
    SELECT 1
    FROM dictionary_coffee_roasters
    WHERE name = 'Полярная смена'
      AND country = 'Руанда'
      AND opened_on = '2021-11-10'
      AND is_deleted = 0
);

INSERT INTO dictionary_coffee_lots (
    name,
    roaster_id,
    arrival_date,
    bags_count,
    price_per_kg,
    description
)
SELECT 'Yirgacheffe Nano Batch', roaster.id, '2026-02-10', 18, 29.90,
       'Цветочный профиль, жасмин, бергамот и длинное чайное послевкусие.'
FROM dictionary_coffee_roasters AS roaster
WHERE roaster.name = 'Солнечный круг'
  AND roaster.country = 'Эфиопия'
  AND roaster.is_deleted = 0
  AND NOT EXISTS (
      SELECT 1
      FROM dictionary_coffee_lots
      WHERE name = 'Yirgacheffe Nano Batch'
        AND arrival_date = '2026-02-10'
        AND is_deleted = 0
  );

INSERT INTO dictionary_coffee_lots (
    name,
    roaster_id,
    arrival_date,
    bags_count,
    price_per_kg,
    description
)
SELECT 'Huila Honey', roaster.id, '2026-03-04', 11, 24.50,
       'Мёд, красное яблоко и мягкая карамель. Отлично подходит для молочных напитков.'
FROM dictionary_coffee_roasters AS roaster
WHERE roaster.name = 'Солнечный круг'
  AND roaster.country = 'Колумбия'
  AND roaster.is_deleted = 0
  AND NOT EXISTS (
      SELECT 1
      FROM dictionary_coffee_lots
      WHERE name = 'Huila Honey'
        AND arrival_date = '2026-03-04'
        AND is_deleted = 0
  );

INSERT INTO dictionary_coffee_lots (
    name,
    roaster_id,
    arrival_date,
    bags_count,
    price_per_kg,
    description
)
SELECT 'Lake Kivu Espresso', roaster.id, '2026-04-16', 14, 27.30,
       'Шоколадный профиль, чёрная слива и плотное тело для эспрессо.'
FROM dictionary_coffee_roasters AS roaster
WHERE roaster.name = 'Полярная смена'
  AND roaster.country = 'Руанда'
  AND roaster.is_deleted = 0
  AND NOT EXISTS (
      SELECT 1
      FROM dictionary_coffee_lots
      WHERE name = 'Lake Kivu Espresso'
        AND arrival_date = '2026-04-16'
        AND is_deleted = 0
  );
