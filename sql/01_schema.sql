-- Rebuilt every time load_data.py runs, so loading twice is safe.
DROP TABLE IF EXISTS trade;
DROP TABLE IF EXISTS products;
DROP TABLE IF EXISTS partners;
DROP TABLE IF EXISTS chapters;

-- Short names for the 2-digit HS chapters (98 and 99 are national codes).
CREATE TABLE chapters (
    hs2   CHAR(2) PRIMARY KEY,
    name  VARCHAR(60) NOT NULL
);

CREATE TABLE partners (
    partner_code  VARCHAR(60) PRIMARY KEY,    -- ISO code such as IND
    partner_name  VARCHAR(100) NOT NULL
);

-- hs8 = the 8-digit product code used by Nepal customs.
CREATE TABLE products (
    hs8          CHAR(8) PRIMARY KEY,
    description  VARCHAR(500) NOT NULL
);

-- One row per year, flow, product and country.
-- hs4 (product group) and hs2 (chapter) come from the HS 2022 version of the
-- code, so the same goods stay in the same group when customs codes change.
-- partner_code UNK = the source published no country detail (all of 2075/76).
CREATE TABLE trade (
    fiscal_year   CHAR(7) NOT NULL,           -- Bikram Sambat, e.g. 2082/83
    flow          VARCHAR(6) NOT NULL,        -- import or export
    hs8           CHAR(8) NOT NULL,
    partner_code  VARCHAR(60) NOT NULL,
    hs4           CHAR(4) NOT NULL,
    hs2           CHAR(2) NOT NULL,
    quantity      DOUBLE NULL,                -- empty when units are mixed
    unit          VARCHAR(10) NULL,
    value_000     DOUBLE NOT NULL,            -- thousand Nepali rupees
    flagged       TINYINT NOT NULL,           -- 1 = the source marks it as suspect
    PRIMARY KEY (flow, fiscal_year, hs8, partner_code),
    INDEX idx_group (hs4),
    FOREIGN KEY (hs2) REFERENCES chapters (hs2),
    FOREIGN KEY (hs8) REFERENCES products (hs8),
    FOREIGN KEY (partner_code) REFERENCES partners (partner_code)
);

INSERT INTO chapters (hs2, name) VALUES
('01', 'Live animals'),
('02', 'Meat'),
('03', 'Fish and seafood'),
('04', 'Dairy, eggs and honey'),
('05', 'Other animal products'),
('06', 'Live trees and plants'),
('07', 'Vegetables'),
('08', 'Fruit and nuts'),
('09', 'Coffee, tea and spices'),
('10', 'Cereals'),
('11', 'Flour, malt and starch'),
('12', 'Oil seeds and medicinal plants'),
('13', 'Gums and resins'),
('14', 'Vegetable plaiting materials'),
('15', 'Fats and oils'),
('16', 'Prepared meat and fish'),
('17', 'Sugar and sweets'),
('18', 'Cocoa'),
('19', 'Cereal and bakery products'),
('20', 'Prepared vegetables and fruit'),
('21', 'Other food preparations'),
('22', 'Drinks and vinegar'),
('23', 'Animal feed and food waste'),
('24', 'Tobacco'),
('25', 'Salt, stone and cement'),
('26', 'Ores and slag'),
('27', 'Mineral fuels and oils'),
('28', 'Inorganic chemicals'),
('29', 'Organic chemicals'),
('30', 'Medicines'),
('31', 'Fertilizers'),
('32', 'Dyes and paints'),
('33', 'Perfume and cosmetics'),
('34', 'Soap and wax'),
('35', 'Starches and glues'),
('36', 'Explosives and matches'),
('37', 'Photographic goods'),
('38', 'Other chemicals'),
('39', 'Plastics'),
('40', 'Rubber'),
('41', 'Raw hides and leather'),
('42', 'Leather goods and bags'),
('43', 'Fur'),
('44', 'Wood'),
('45', 'Cork'),
('46', 'Straw goods'),
('47', 'Wood pulp'),
('48', 'Paper'),
('49', 'Books and printed matter'),
('50', 'Silk'),
('51', 'Wool'),
('52', 'Cotton'),
('53', 'Other plant fibres'),
('54', 'Man-made filaments'),
('55', 'Man-made staple fibres'),
('56', 'Felt, yarn and rope'),
('57', 'Carpets'),
('58', 'Special woven fabrics'),
('59', 'Coated textiles'),
('60', 'Knitted fabrics'),
('61', 'Knitted clothing'),
('62', 'Clothing, not knitted'),
('63', 'Other textile articles'),
('64', 'Shoes'),
('65', 'Hats'),
('66', 'Umbrellas'),
('67', 'Feathers and artificial flowers'),
('68', 'Stone and cement articles'),
('69', 'Ceramics'),
('70', 'Glass'),
('71', 'Pearls, gems and gold'),
('72', 'Iron and steel'),
('73', 'Iron and steel articles'),
('74', 'Copper'),
('75', 'Nickel'),
('76', 'Aluminium'),
('77', '(Reserved)'),
('78', 'Lead'),
('79', 'Zinc'),
('80', 'Tin'),
('81', 'Other base metals'),
('82', 'Tools and cutlery'),
('83', 'Other metal articles'),
('84', 'Machinery'),
('85', 'Electrical machinery and electronics'),
('86', 'Railway equipment'),
('87', 'Vehicles'),
('88', 'Aircraft'),
('89', 'Ships and boats'),
('90', 'Optical and medical instruments'),
('91', 'Clocks and watches'),
('92', 'Musical instruments'),
('93', 'Arms and ammunition'),
('94', 'Furniture and bedding'),
('95', 'Toys and sports goods'),
('96', 'Other manufactured articles'),
('97', 'Art and antiques'),
('98', 'National special codes'),
('99', 'National special codes');
