-- Which class buffs stack with each other, which trainer spells are gone, and class fixes, for the world database. Safe to run again.
-- Brings the groups imported by tools/dbc-merge/worldimport.py up to CoA's rules of December 2026.
-- Stack rule 5 (a weaker buff is refused, only effects of the same kind are compared) needs a worldserver that knows it;
-- an older one reports those rows in the log and ignores them.
START TRANSACTION;

-- The Ranger's Cure Leather recipes: they made reagents for crafts that are free now (tools/dbc-merge/freecrafts.py).
DELETE FROM `trainer_spell` WHERE `SpellId` IN (804790, 804791, 804792, 804793, 804794, 804795, 804796);

DELETE FROM `spell_group` WHERE `id` IN (
    2110001, 2110002, 2110003, 2110004, 2110005, 2110006, 2110012, 2113001, 2113002, 2113003, 2113004, 2113005, 2113006,
    2113007, 2113008, 2113009, 2113010, 2113011, 2113012, 2113013, 2113014, 2113015);

INSERT INTO `spell_group` (`id`, `spell_id`) VALUES
(2110001, 300857),
(2110001, 561237),
(2110001, 561241),
(2110001, 680303),
(2110001, 680306),
(2110001, 680308),
(2110001, 680312),
(2110001, 706634),
(2110001, 706741),
(2110001, 707679),
(2110001, 707680),
(2110001, 707681),
(2110001, 707682),
(2110001, 707683),
(2110001, 800212),
(2110001, 803177),
(2110002, 680286),
(2110002, 680298),
(2110002, 680299),
(2110002, 680302),
(2110002, 706630),
(2110002, 800198),
(2110002, 800199),
(2110002, 803667),
(2110002, 803730),
(2110003, 572384),
(2110003, 572390),
(2110003, 680294),
(2110003, 680310),
(2110003, 680315),
(2110003, 706742),
(2110003, 707671),
(2110003, 712458),
(2110003, 800197),
(2110003, 800266),
(2110004, 523478),
(2110004, 523485),
(2110004, 523489),
(2110004, 523510),
(2110004, 523513),
(2110004, 570752),
(2110004, 570756),
(2110004, 803651),
(2110004, 803657),
(2110005, 560294),
(2110005, 572400),
(2110005, 572404),
(2110005, 680307),
(2110005, 680872),
(2110005, 801523),
(2110005, 802830),
(2110005, 802831),
(2110005, 802832),
(2110005, 802833),
(2110005, 802834),
(2110006, 561236),
(2110006, 561242),
(2110006, 561386),
(2110006, 561387),
(2110006, 572552),
(2110006, 572553),
(2110006, 572629),
(2110006, 572630),
(2110012, 572787),
(2110012, 572790),
(2110012, 572791),
(2110012, 573067),
(2110012, 575040),
(2110012, 575045),
(2110012, 681442),
(2110012, 707684),
(2110012, 707689),
(2110012, 707693),
(2110012, 712459),
(2110012, 712460),
(2113001, 704540),
(2113001, 705070),
(2113001, 705156),
(2113001, 803958),
(2113001, 805442),
(2113001, 806124),
(2113002, 300871),
(2113002, 524854),
(2113002, 560001),
(2113002, 560531),
(2113002, 560550),
(2113002, 560593),
(2113002, 704994),
(2113002, 706633),
(2113002, 804730),
(2113003, 300730),
(2113003, 685028),
(2113003, 705094),
(2113003, 707541),
(2113003, 707547),
(2113004, 560295),
(2113004, 561243),
(2113004, 578344),
(2113004, 800195),
(2113004, 803731),
(2113005, 691726),
(2113005, 503719),
(2113005, 560821),
(2113005, 582766),
(2113005, 680876),
(2113005, 800086),
(2113006, 300929),
(2113006, 300944),
(2113006, 300961),
(2113006, 300963),
(2113006, 503738),
(2113006, 520371),
(2113006, 560528),
(2113006, 560534),
(2113006, 560545),
(2113007, 300957),
(2113007, 300959),
(2113007, 560525),
(2113007, 560526),
(2113007, 560527),
(2113007, 560537),
(2113007, 560541),
(2113007, 680476),
(2113007, 704644),
(2113007, 804257),
(2113008, 504215),
(2113008, 560946),
(2113008, 685029),
(2113008, 804035),
(2113008, 806360),
(2113009, 520492),
(2113009, 520493),
(2113009, 520835),
(2113009, 560567),
(2113009, 804456),
(2113009, 807560),
(2113010, 300872),
(2113010, 300876),
(2113010, 503707),
(2113010, 560540),
(2113010, 560542),
(2113010, 560549),
(2113010, 705031),
(2113010, 706632),
(2113010, 804731),
(2113011, 300515),
(2113011, 504348),
(2113011, 560547),
(2113011, 704623),
(2113011, 705811),
(2113011, 804705),
(2113012, 691563),
(2113012, 504159),
(2113012, 704632),
(2113012, 803511),
(2113012, 805443),
(2113012, 805888),
(2113013, 560289),
(2113013, 560290),
(2113013, 560291),
(2113013, 560292),
(2113013, 560293),
(2113013, 561389),
(2113013, 561392),
(2113013, 572810),
(2113013, 572817),
(2113013, 680289),
(2113013, 680291),
(2113013, 681160),
(2113013, 800194),
(2113013, 800852),
(2113013, 803649),
(2113013, 803658),
(2113013, 803665),
(2113013, 804018),
(2113013, 808060),
(2113014, 300856),
(2113014, 578126),
(2113014, 578130),
(2113014, 680280),
(2113014, 680300),
(2113014, 706589),
(2113015, 300565),
(2113015, 300873),
(2113015, 300877),
(2113015, 300879),
(2113015, 300888),
(2113015, 300889),
(2113015, 300958),
(2113015, 300968),
(2113015, 301974),
(2113015, 520372),
(2113015, 560533),
(2113015, 560535),
(2113015, 560539),
(2113015, 560568),
(2113015, 680709),
(2113015, 800031);

DELETE FROM `spell_group_stack_rules` WHERE `group_id` IN (
    2110001, 2110002, 2110003, 2110004, 2110005, 2110006, 2110012, 2113001, 2113002, 2113003, 2113004, 2113005, 2113006,
    2113007, 2113008, 2113009, 2113010, 2113011, 2113012, 2113013, 2113014, 2113015);

INSERT INTO `spell_group_stack_rules` (`group_id`, `stack_rule`, `description`) VALUES
(2110001, 1, 'CoA class buffs: agility'),
(2110002, 1, 'CoA class buffs: stamina'),
(2110003, 1, 'CoA class buffs: attack power'),
(2110004, 1, 'CoA class buffs: armor and all attributes'),
(2110005, 1, 'CoA class buffs: spirit'),
(2110006, 1, 'CoA class buffs: all attributes percent'),
(2110012, 1, 'CoA class buffs: spell power'),
(2113001, 1, 'CoA class support buffs: ap:melee, ap:ranged, spell_power:127'),
(2113002, 1, 'CoA class auras: ap_pct:melee, ap_pct:ranged'),
(2113003, 1, 'CoA class auras: armor'),
(2113004, 1, 'CoA class buffs: cost_pct:127'),
(2113005, 1, 'CoA class support buffs: crit:SPELL_AURA_MOD_CRIT_PCT'),
(2113006, 1, 'CoA class auras: damage_pct:127'),
(2113007, 1, 'CoA class auras: haste:SPELL_AURA_HASTE_SPELLS'),
(2113008, 1, 'CoA class support buffs: haste:SPELL_AURA_HASTE_SPELLS, haste:SPELL_AURA_MOD_MELEE_RANGED_HASTE'),
(2113009, 1, 'CoA class support buffs: haste:SPELL_AURA_MOD_CASTING_SPEED_NOT_STACK, haste:SPELL_AURA_MOD_MELEE_RANGED_HASTE'),
(2113010, 1, 'CoA class auras: haste:SPELL_AURA_MOD_MELEE_RANGED_HASTE'),
(2113011, 1, 'CoA class auras: healing_taken_pct'),
(2113012, 1, 'CoA class auras: hit:all'),
(2113013, 1, 'CoA class buffs: regen:0'),
(2113014, 1, 'CoA class buffs: stat:0'),
(2113015, 1, 'CoA class auras: crit:SPELL_AURA_MOD_CRIT_PCT');

DELETE FROM `spell_group` WHERE `id` IN (
    2106090, 2106091, 2106092, 2106093, 2106094, 2106095, 2106096, 2106097, 2106098, 2106099, 2106100);

INSERT INTO `spell_group` (`id`, `spell_id`) VALUES
(2106090, 572173),
(2106090, 572177),
(2106091, 561244),
(2106091, 561247),
(2106092, 561248),
(2106092, 561251),
(2106093, 582533),
(2106093, 582536),
(2106094, 561252),
(2106094, 561255),
(2106095, 561256),
(2106095, 561259),
(2106096, 581314),
(2106096, 582261),
(2106097, 680303),
(2106097, 707679),
(2106097, 707680),
(2106097, 707681),
(2106097, 707682),
(2106097, 707683),
(2106098, 681160),
(2106098, 800852),
(2106099, 560289),
(2106099, 560290),
(2106099, 560291),
(2106099, 560292),
(2106099, 560293),
(2106099, 680289),
(2106099, 800194),
(2106100, 561389),
(2106100, 561392);

DELETE FROM `spell_group_stack_rules` WHERE `group_id` IN (
    2106090, 2106091, 2106092, 2106093, 2106094, 2106095, 2106096, 2106097, 2106098, 2106099, 2106100);

INSERT INTO `spell_group_stack_rules` (`group_id`, `stack_rule`, `description`) VALUES
(2106090, 4, 'Chill of the Tomb and Greater Chill of the Tomb: strongest stays'),
(2106091, 4, 'Runemaster Frost Inscriptions: strongest stays'),
(2106092, 4, 'Runemaster Fire Inscriptions: strongest stays'),
(2106093, 4, 'Fire Protection and Greater Fire Protection: strongest stays'),
(2106094, 4, 'Runemaster Arcane Inscriptions: strongest stays'),
(2106095, 4, 'Runemaster Nature Inscriptions: strongest stays'),
(2106096, 4, 'Essence of Nature and Greater Essence of Nature: strongest stays'),
(2106097, 4, 'Inquisitor''s Edict and Greater Inquisitor''s Edict: strongest stays'),
(2106098, 4, 'Devotion of Grace and Greater Devotion of Grace: strongest stays'),
(2106099, 4, 'Void Blessing and Greater Void Blessing: strongest stays'),
(2106100, 4, 'Whispers of Y''shaarj and Greater Whispers of Y''shaarj: strongest stays');

DELETE FROM `spell_group` WHERE `id` = 2100008;

INSERT INTO `spell_group` (`id`, `spell_id`) VALUES
(2100008, 802313),
(2100008, 572116);

DELETE FROM `spell_group_stack_rules` WHERE `group_id` = 2100008;

INSERT INTO `spell_group_stack_rules` (`group_id`, `stack_rule`, `description`) VALUES
(2100008, 4, 'Bloodmage: Bloodthorns and Greater Bloodthorns - exclusive, highest wins');

DELETE FROM `spell_group` WHERE `id` = 2000181 AND `spell_id` = 582766;

INSERT INTO `spell_group` (`id`, `spell_id`) VALUES (2000181, 582766);

DELETE FROM `spell_group` WHERE `id` = 2000182 AND `spell_id` = 685029;

INSERT INTO `spell_group` (`id`, `spell_id`) VALUES (2000182, 685029);

DELETE FROM `spell_group` WHERE `id` = 1078 AND `spell_id` IN (523478, 523495);

DELETE FROM `spell_group` WHERE `id` = 1089 AND `spell_id` IN (523478, 523495);

INSERT INTO `spell_group` (`id`, `spell_id`) VALUES
(1089, 523478),
(1089, 523495);

DELETE FROM `spell_group` WHERE `id` = 2110004 AND `spell_id` = 523495;

DELETE FROM `spell_group` WHERE `id` = 1154 AND `spell_id` IN (523478, 523495);

INSERT INTO `spell_group` (`id`, `spell_id`) VALUES
(1154, 523478),
(1154, 523495);

DELETE FROM `spell_group` WHERE `id` = 1155;

INSERT INTO `spell_group` (`id`, `spell_id`) VALUES
(1155, 680389),
(1155, 680390),
(1155, 680456);

DELETE FROM `spell_group_stack_rules` WHERE `group_id` = 1155;

INSERT INTO `spell_group_stack_rules` (`group_id`, `stack_rule`, `description`) VALUES
(1155, 2, 'Local Chronomancer: one active Temporal self buff per caster');

DELETE FROM `spell_group` WHERE `id` = 2000185 AND `spell_id` = 300969;

INSERT INTO `spell_group` (`id`, `spell_id`) VALUES (2000185, 300969);

DELETE FROM `spell_group` WHERE `id` = 2114001;

INSERT INTO `spell_group` (`id`, `spell_id`) VALUES
(2114001, 706630),
(2114001, 680299),
(2114001, 572400),
(2114001, 572404);

DELETE FROM `spell_group_stack_rules` WHERE `group_id` = 2114001;

INSERT INTO `spell_group_stack_rules` (`group_id`, `stack_rule`, `description`) VALUES
(2114001, 2, 'Bloodmage: Offerings - one active Offering per caster per target');

DELETE FROM `spell_group_stack_rules` WHERE `group_id` IN (
    1039, 1040, 1041, 1042, 1043, 1044, 1116, 2110001, 2110002, 2110003, 2110004, 2110005, 2110006, 2110012, 2113001,
    2113004, 2113005, 2113008, 2113009, 2113013, 2113014);

INSERT INTO `spell_group_stack_rules` (`group_id`, `stack_rule`, `description`) VALUES
(1039, 5, 'Local CoA: Knight\'s Edict and Greater Knight\'s Edict'),
(1040, 5, 'Local CoA: Inquisitor\'s Edict and Greater Inquisitor\'s Edict'),
(1041, 5, 'Local CoA: Witching Edict and Greater Witching Edict'),
(1042, 5, 'Local CoA: Etching of the Dextrous and its Greater version'),
(1043, 5, 'Local CoA: Etching of the Leylines and its Greater version'),
(1044, 5, 'Local CoA: Etching of the Magi and its Greater version'),
(1116, 5, 'Local CoA: Toxic Pheromones and Greater Toxic Pheromones'),
(2110001, 5, 'CoA class buffs: agility'),
(2110002, 5, 'CoA class buffs: stamina'),
(2110003, 5, 'CoA class buffs: attack power'),
(2110004, 5, 'CoA class buffs: armor and all attributes'),
(2110005, 5, 'CoA class buffs: spirit'),
(2110006, 5, 'CoA class buffs: all attributes percent'),
(2110012, 5, 'CoA class buffs: spell power'),
(2113001, 5, 'CoA class support buffs: ap:melee, ap:ranged, spell_power:127'),
(2113004, 5, 'CoA class buffs: cost_pct:127'),
(2113005, 5, 'CoA class support buffs: crit:SPELL_AURA_MOD_CRIT_PCT'),
(2113008, 5, 'CoA class support buffs: haste:SPELL_AURA_HASTE_SPELLS, haste:SPELL_AURA_MOD_MELEE_RANGED_HASTE'),
(2113009, 5, 'CoA class support buffs: haste:SPELL_AURA_MOD_CASTING_SPEED_NOT_STACK, haste:SPELL_AURA_MOD_MELEE_RANGED_HASTE'),
(2113013, 5, 'CoA class buffs: regen:0'),
(2113014, 5, 'CoA class buffs: stat:0');

DELETE FROM `spell_group` WHERE `id` BETWEEN 2110740 AND 2110752;

INSERT INTO `spell_group` (`id`, `spell_id`) VALUES
(2110740, 680307),
(2110740, 801523),
(2110741, 680315),
(2110741, 706742),
(2110742, 803658),
(2110742, 803665),
(2110743, 680312),
(2110743, 803177),
(2110744, 803651),
(2110744, 803657),
(2110745, 680308),
(2110745, 800212),
(2110746, 680306),
(2110746, 706634),
(2110747, 572629),
(2110747, 572630),
(2110748, 680291),
(2110748, 804018),
(2110749, 300857),
(2110750, 680302),
(2110751, 572810),
(2110751, 572817),
(2110752, 680310),
(2110752, 800197);

DELETE FROM `spell_group` WHERE `id` IN (1135, 1136, 1138, 1154, 1160, 1171, 1210, 103955)
    AND `spell_id` BETWEEN -2110752 AND -2110740;

INSERT INTO `spell_group` (`id`, `spell_id`) VALUES
(1135, -2110740),
(1136, -2110741),
(1136, -2110742),
(1138, -2110743),
(1138, -2110744),
(1154, -2110745),
(1160, -2110746),
(1160, -2110747),
(1171, -2110748),
(1210, -2110749),
(1210, -2110750),
(103955, -2110751),
(103955, -2110752);

-- Class fixes that CoA made after the import's source (upstream azerothcore-wotlk-coa of 2026-12-27), with this
-- project's spell numbers. The script names need a worldserver of the same age or newer.

-- Bloodmage: Blood Shards
DELETE FROM `spell_script_names` WHERE `spell_id` = 804849 AND `ScriptName` = 'aura_ascension_bloodmage_blood_shards';
INSERT INTO `spell_script_names` (`spell_id`, `ScriptName`) VALUES
(804849, 'aura_ascension_bloodmage_blood_shards');
DELETE FROM `spell_proc` WHERE `SpellId` = 804849;
INSERT INTO `spell_proc` (`SpellId`, `SchoolMask`, `SpellFamilyName`, `SpellFamilyMask0`, `SpellFamilyMask1`, `SpellFamilyMask2`, `ProcFlags`, `SpellTypeMask`, `SpellPhaseMask`, `HitMask`, `AttributesMask`, `DisableEffectsMask`, `ProcsPerMinute`, `Chance`, `Cooldown`, `Charges`) VALUES
(804849, 32, 0, 0, 0, 0, 262144, 1, 2, 3, 0, 0, 0, 100, 0, 0);

-- Venomancer: Mending Mist picks its own targets
DELETE FROM `spell_script_names` WHERE `ScriptName` = 'spell_ascension_venomancer_mending_mist_targets';
INSERT INTO `spell_script_names` (`spell_id`, `ScriptName`) VALUES
(800899, 'spell_ascension_venomancer_mending_mist_targets'),
(502951, 'spell_ascension_venomancer_mending_mist_targets'),
(502952, 'spell_ascension_venomancer_mending_mist_targets'),
(502953, 'spell_ascension_venomancer_mending_mist_targets'),
(502954, 'spell_ascension_venomancer_mending_mist_targets'),
(502955, 'spell_ascension_venomancer_mending_mist_targets'),
(502956, 'spell_ascension_venomancer_mending_mist_targets'),
(502957, 'spell_ascension_venomancer_mending_mist_targets');

-- Witch Doctor: Shadowhunting
DELETE FROM `spell_proc` WHERE `SpellId` = 807450;
INSERT INTO `spell_proc` (`SpellId`, `SchoolMask`, `SpellFamilyName`, `SpellFamilyMask0`, `SpellFamilyMask1`, `SpellFamilyMask2`, `ProcFlags`, `SpellTypeMask`, `SpellPhaseMask`, `HitMask`, `AttributesMask`, `DisableEffectsMask`, `ProcsPerMinute`, `Chance`, `Cooldown`, `Charges`) VALUES
(807450, 0, 0, 0, 0, 0, 327680, 1, 2, 3, 2, 0, 0, 0, 3000, 0);
DELETE FROM `spell_script_names` WHERE `spell_id` = 504582 AND `ScriptName` = 'spell_ascension_witch_doctor_spirit_volley';
INSERT INTO `spell_script_names` (`spell_id`, `ScriptName`) VALUES
(504582, 'spell_ascension_witch_doctor_spirit_volley');

-- Primalist: Grovekeeper; Boulder Dash scales with attack power
UPDATE `spell_proc` SET `Cooldown` = 250 WHERE `SpellId` = 806536;
UPDATE `spell_proc` SET `Cooldown` = 100 WHERE `SpellId` = 803973;
DELETE FROM `spell_bonus_data` WHERE `entry` IN (692082, 520412);
INSERT INTO `spell_bonus_data` (`entry`, `direct_bonus`, `dot_bonus`, `ap_bonus`, `ap_dot_bonus`, `comments`) VALUES
(692082, 0, 0, 0.3, 0, 'Primalist: Boulder Dash - 0 SP, 0.30 AP'),
(520412, 0, 0, 0, 0, 'Primalist: Earthquake - base damage only');
DELETE FROM `spell_script_names`
WHERE (`spell_id` IN (504824, 505208) AND `ScriptName` = 'aura_ascension_grove_guardian_pulse')
   OR (`spell_id` = 692082 AND `ScriptName` = 'spell_ascension_boulder_dash_damage');
INSERT INTO `spell_script_names` (`spell_id`, `ScriptName`) VALUES
(692082, 'spell_ascension_boulder_dash_damage'),
(504824, 'aura_ascension_grove_guardian_pulse'),
(505208, 'aura_ascension_grove_guardian_pulse');

-- Venomancer: Cloud of Rot has a target cap
DELETE FROM `spell_script_names` WHERE `spell_id` = 652702 AND `ScriptName` = 'aura_ascension_venomancer_target_cap';
INSERT INTO `spell_script_names` (`spell_id`, `ScriptName`) VALUES (652702, 'aura_ascension_venomancer_target_cap');

-- Class auras that raise healing taken: only the same effect excludes another
DELETE FROM `spell_group_stack_rules` WHERE `group_id` = 2113011;
INSERT INTO `spell_group_stack_rules` (`group_id`, `stack_rule`, `description`) VALUES
(2113011, 3, 'CoA class auras: healing_taken_pct');

-- Runemaster: the glyph of Unleashed Frost scales with spell power
DELETE FROM `spell_bonus_data` WHERE `entry` = 520096;
INSERT INTO `spell_bonus_data` (`entry`, `direct_bonus`, `dot_bonus`, `ap_bonus`, `ap_dot_bonus`, `comments`) VALUES
(520096, 0.25, 0, 0, 0, 'Ascension Runemaster Unleashed Frost Glyph');

-- Runemaster: an Etching keeps the amount it was cast with
DELETE FROM `spell_script_names` WHERE `spell_id` IN (561236, 561242, 560295, 561243) AND `ScriptName` = 'spell_ascension_runemaster_etching_cast_amount';
INSERT INTO `spell_script_names` (`spell_id`, `ScriptName`) VALUES
(561236, 'spell_ascension_runemaster_etching_cast_amount'),
(561242, 'spell_ascension_runemaster_etching_cast_amount'),
(560295, 'spell_ascension_runemaster_etching_cast_amount'),
(561243, 'spell_ascension_runemaster_etching_cast_amount');

-- Barbarian: Ale of The God-King also procs from melee spells, God-King's Might chains natively, the Honored Ancestor knows its spells
DELETE FROM `spell_proc` WHERE `SpellId` IN (805780, 573064, 573224, 573225, 573077);
INSERT INTO `spell_proc` (`SpellId`, `SchoolMask`, `SpellFamilyName`, `SpellFamilyMask0`, `SpellFamilyMask1`, `SpellFamilyMask2`, `ProcFlags`, `SpellTypeMask`, `SpellPhaseMask`, `HitMask`, `AttributesMask`, `DisableEffectsMask`, `ProcsPerMinute`, `Chance`, `Cooldown`, `Charges`) VALUES
(805780, 0, 0, 0, 0, 0, 20, 1, 2, 9283, 2, 0, 0, 100, 250, 10),
(573064, 0, 0, 0, 0, 0, 20, 1, 2, 9283, 2, 0, 0, 100, 250, 10),
(573224, 0, 0, 0, 0, 0, 20, 1, 2, 9283, 2, 0, 0, 100, 250, 10),
(573225, 0, 0, 0, 0, 0, 20, 1, 2, 9283, 2, 0, 0, 100, 250, 10),
(573077, 0, 0, 0, 0, 0, 20, 1, 2, 9283, 2, 0, 0, 100, 250, 10);
DELETE FROM `spell_script_names`
WHERE `spell_id` = 805785 AND `ScriptName` = 'spell_ascension_barbarian_conversion';
DELETE FROM `creature_template_spell` WHERE `CreatureID` = 51265;
INSERT INTO `creature_template_spell` (`CreatureID`, `Index`, `Spell`) VALUES
(51265, 0, 800478),
(51265, 1, 800477),
(51265, 2, 800476);

-- Primalist: Earthquake and Seismic Tremor scale with Nature spell power, Totem Warrior and Savage Frenzy
DELETE FROM `spell_bonus_data` WHERE `entry` IN (520412, 680442);
INSERT INTO `spell_bonus_data` (`entry`, `direct_bonus`, `dot_bonus`, `ap_bonus`, `ap_dot_bonus`, `comments`) VALUES
(520412, 0, 0.3, 0, 0, 'Primalist: Earthquake - 0.30 Nature SP, 0 AP'),
(680442, 0.6, 0.55, 0, 0, 'Primalist: Seismic Tremor - direct 0.60 and periodic 0.55 Nature SP');
DELETE FROM `spell_script_names`
WHERE `spell_id` = 504240 AND `ScriptName` = 'spell_ascension_totem_warrior';
DELETE FROM `spell_script_names`
WHERE (`spell_id` = 806549 AND `ScriptName` IN ('spell_ascension_savage_frenzy', 'aura_ascension_son_of_ursoc'))
   OR (`spell_id` = 807286 AND `ScriptName` = 'aura_ascension_son_of_ursoc');
INSERT INTO `spell_script_names` (`spell_id`, `ScriptName`) VALUES
(806549, 'spell_ascension_savage_frenzy'),
(807286, 'aura_ascension_son_of_ursoc');

-- Ranger: Dragonhawk, Pecking, Falcon Rush and Wild Strike
DELETE FROM `creature_template_addon` WHERE `entry` = 52393;
INSERT INTO `creature_template_addon` (`entry`, `path_id`, `mount`, `bytes1`, `bytes2`, `emote`, `visibilityDistanceType`, `auras`) VALUES
(52393, 0, 0, 0, 0, 0, 0, '681394 803504');
DELETE FROM `spell_proc` WHERE `SpellId` = 803504;
INSERT INTO `spell_proc` (`SpellId`, `SchoolMask`, `SpellFamilyName`, `SpellFamilyMask0`, `SpellFamilyMask1`, `SpellFamilyMask2`, `ProcFlags`, `SpellTypeMask`, `SpellPhaseMask`, `HitMask`, `AttributesMask`, `DisableEffectsMask`, `ProcsPerMinute`, `Chance`, `Cooldown`, `Charges`) VALUES
(803504, 0, 0, 0, 0, 0, 20, 1, 2, 0, 2, 0, 0, 0, 0, 0);
DELETE FROM `spell_bonus_data` WHERE `entry` IN (570749, 800295, 705895);
INSERT INTO `spell_bonus_data` (`entry`, `direct_bonus`, `dot_bonus`, `ap_bonus`, `ap_dot_bonus`, `comments`) VALUES
(570749, 0, 0, 0.28, 0, 'Ranger - Pecking'),
(800295, 0, 0, 0.24, 0, 'Ranger - Falcon Rush'),
(705895, 0, 0, 0.52, 0, 'Ranger - Dragonhawk Strike');
DELETE FROM `spell_script_names` WHERE `spell_id` = 570737 AND `ScriptName` = 'aura_ascension_ranger_pecking';
INSERT INTO `spell_script_names` (`spell_id`, `ScriptName`) VALUES
(570737, 'aura_ascension_ranger_pecking');
DELETE FROM `spell_script_names`
WHERE `spell_id` IN (800083, 692793, 692794, 692795, 692796, 692797, 692798, 692799, 692800, 692801, 692802, 692803)
AND `ScriptName` = 'spell_ascension_ranger_wild_strike';
INSERT INTO `spell_script_names` (`spell_id`, `ScriptName`) VALUES
(800083, 'spell_ascension_ranger_wild_strike'),
(692793, 'spell_ascension_ranger_wild_strike'),
(692794, 'spell_ascension_ranger_wild_strike'),
(692795, 'spell_ascension_ranger_wild_strike'),
(692796, 'spell_ascension_ranger_wild_strike'),
(692797, 'spell_ascension_ranger_wild_strike'),
(692798, 'spell_ascension_ranger_wild_strike'),
(692799, 'spell_ascension_ranger_wild_strike'),
(692800, 'spell_ascension_ranger_wild_strike'),
(692801, 'spell_ascension_ranger_wild_strike'),
(692802, 'spell_ascension_ranger_wild_strike'),
(692803, 'spell_ascension_ranger_wild_strike');

-- Runemaster: triggered hits proc the engravings, no cooldown on Arcane Engraving, Leyfrost counts Fracture
UPDATE `spell_proc` SET `AttributesMask` = `AttributesMask` | 2 WHERE `SpellId` IN (653211, 653216, 653221, 653225, 653266, 653267);
UPDATE `spell_proc` SET `Cooldown` = 0 WHERE `SpellId` = 653267;
UPDATE `spell_proc` SET `SpellFamilyMask2` = `SpellFamilyMask2` | 67108864 WHERE `SpellId` = 712464;

-- Necromancer: every Skeletal Rogue adds to one stack of Decaying Poison
DELETE FROM `spell_custom_attr` WHERE `spell_id` = 805024;
INSERT INTO `spell_custom_attr` (`spell_id`, `attributes`) VALUES
(805024, 4194304);

-- Stormbringer: Raging Storm ends with Thunder King
DELETE FROM `spell_linked_spell` WHERE `spell_trigger` = -804591 AND `spell_effect` = -800014 AND `type` = 0;
INSERT INTO `spell_linked_spell` (`spell_trigger`, `spell_effect`, `type`, `comment`) VALUES
(-804591, -800014, 0, 'CoA Thunder King: remove Raging Storm when it ends');

-- Stormbringer: Blessing of Lei Shen
DELETE FROM `spell_script_names` WHERE `spell_id` = 561228 AND `ScriptName` = 'aura_ascension_blessing_of_lei_shen';
INSERT INTO `spell_script_names` (`spell_id`, `ScriptName`) VALUES
(561228, 'aura_ascension_blessing_of_lei_shen');
DELETE FROM `spell_proc` WHERE `SpellId` = 561228;
INSERT INTO `spell_proc` (`SpellId`, `SchoolMask`, `SpellFamilyName`, `SpellFamilyMask0`, `SpellFamilyMask1`,
    `SpellFamilyMask2`, `ProcFlags`, `SpellTypeMask`, `SpellPhaseMask`, `HitMask`, `AttributesMask`,
    `DisableEffectsMask`, `ProcsPerMinute`, `Chance`, `Cooldown`, `Charges`) VALUES
(561228, 0, 22, 0, 65536, 0, 262144, 1, 2, 3, 0, 0, 0, 100, 0, 0);

-- Chronomancer: Time Means Nothing and Time Loop
DELETE FROM `spell_proc` WHERE `SpellId` = 572357;
INSERT INTO `spell_proc` (`SpellId`, `SchoolMask`, `SpellFamilyName`, `SpellFamilyMask0`, `SpellFamilyMask1`,
    `SpellFamilyMask2`, `ProcFlags`, `SpellTypeMask`, `SpellPhaseMask`, `HitMask`, `AttributesMask`,
    `DisableEffectsMask`, `ProcsPerMinute`, `Chance`, `Cooldown`, `Charges`) VALUES
(572357, 0, 28, 0, 4096, 33554432, 65536, 1, 2, 0, 2, 0, 0, 100, 0, 0);

-- Primalist: Spirits of Life strike once in melee
UPDATE `creature_template` SET `ScriptName` = 'npc_ascension_spirit_of_life' WHERE `entry` = 840002;

-- Model sizes of the class creatures (creature_model_info). The server spawns no creature whose display has no row here:
-- most Necromancer minions, the Guardian's standards, the Witch Doctor's idols and the Tinker's devices did not appear.
-- Only displays of the merged CreatureDisplayInfo.dbc; rows already there stay.
INSERT IGNORE INTO `creature_model_info` (`DisplayID`, `BoundingRadius`, `CombatReach`, `Gender`, `DisplayID_Other_Gender`) VALUES
(7654, 0.389, 1.5, 2, 0),
(33924, 0.6111, 2.031, 2, 0),
(35355, 0.61111, 2.03128, 2, 0),
(40388, 0.61111, 2.03128, 2, 0),
(49116, 0.61111, 2.03128, 2, 0),
(49146, 0.24444, 0.8124, 2, 0),
(58182, 0.61111, 2.03128, 2, 0),
(64748, 0.60938, 0.3, 2, 0),
(65108, 0.01, 1, 2, 0),
(75961, 2.03128, 1, 2, 0),
(80954, 0.61111, 2.03128, 2, 0),
(93307, 0.389, 1.5, 2, 0),
(94074, 1, 1, 0, 0),
(94473, 2.03128, 1, 2, 0),
(94932, 2.03128, 1, 2, 0),
(94943, 0.61111, 2.03128, 2, 0),
(95426, 0.6111, 2.031, 2, 0),
(98192, 2.03128, 1, 2, 0),
(100003, 1, 2, 2, 0),
(101201, 1, 1, 0, 0),
(106677, 0.61111, 2.03128, 2, 0),
(110049, 2.03128, 1, 2, 0),
(111212, 1, 1, 0, 0),
(111213, 1, 1, 0, 0),
(128263, 0.5, 1, 2, 0),
(131041, 0.5, 0, 2, 0),
(135809, 0.5, 0, 2, 0),
(136859, 2.03128, 1, 2, 0),
(137539, 0.5, 0, 2, 0),
(137630, 1, 1, 0, 0),
(142067, 1, 1, 2, 0),
(147831, 0.5, 1, 2, 0),
(147832, 0.5, 1, 2, 0),
(147833, 0.5, 1, 2, 0),
(147834, 0.5, 1, 2, 0),
(148833, 0.5, 1, 2, 0),
(148834, 0.5, 1, 2, 0),
(154351, 0.5, 0, 2, 0),
(173031, 0.8091, 2.325, 0, 0),
(200003, 1, 2, 2, 0),
(211120, 0.61111, 2.03128, 2, 0),
(223570, 1, 1, 2, 0),
(236827, 0.389, 1.5, 2, 0),
(274803, 0.61111, 2.03128, 2, 0),
(280072, 1, 1, 0, 0),
(310061, 0.6111, 2.031, 2, 0),
(328642, 0.306, 1.5, 0, 0),
(337532, 2.03128, 1.25, 2, 0),
(401712, 0.3, 1, 2, 0),
(401941, 0.3, 1, 2, 0),
(402059, 0.6111, 2.031, 2, 0),
(404286, 0.3, 1, 2, 0),
(405700, 0.3, 1, 2, 0),
(406700, 0.3, 1, 2, 0),
(407073, 0.3, 1, 2, 0),
(407282, 2.44, 1.5, 2, 0),
(407828, 0.5, 0, 2, 0),
(408331, 0.3, 1, 2, 0),
(410144, 0.3, 1, 2, 0),
(410145, 0.3, 1, 2, 0),
(410147, 0.3, 1, 2, 0),
(410389, 0.3, 1, 2, 0),
(411030, 0.3, 1, 2, 0),
(411083, 0.3, 1, 2, 0),
(411372, 1, 1, 0, 0),
(411428, 0.3, 1, 2, 0),
(412059, 0.5, 1, 2, 0),
(412985, 0.3, 1, 2, 0),
(416909, 0.3, 1, 2, 0),
(421460, 1, 1, 0, 0),
(421993, 0.3, 1, 2, 0),
(427391, 0.3, 1, 2, 0),
(427586, 1, 1, 2, 0),
(427990, 1, 1, 0, 0),
(460733, 0.5, 0, 2, 0),
(461007, 1, 1, 0, 0),
(461411, 0.3, 1, 2, 0),
(461414, 0.3, 1, 2, 0),
(461417, 0.3, 1, 2, 0),
(462071, 1, 1, 0, 0),
(462514, 0.3, 1, 2, 0),
(561413, 0.3, 1, 2, 0),
(600001, 0.6111, 2.031, 2, 0),
(759611, 2.03128, 1, 2, 0),
(916645, 0.6111, 2.031, 2, 0),
(945383, 0.73332, 2.4, 2, 0),
(977363, 0.50833, 1.57374, 2, 0),
(999418, 0.306, 1.5, 0, 0),
(999419, 0, 0, 0, 0),
(999420, 0.903, 2, 2, 0),
(999423, 0.25973, 0.85, 2, 0),
(999424, 1.0491, 1.95, 0, 0),
(999425, 0.591, 2.25, 2, 0),
(999427, 0.6, 1.2, 2, 0),
(999430, 0.15, 0.25, 2, 0),
(999432, 0.375, 0.9375, 1, 0),
(999433, 1.15, 1.15, 2, 0),
(999434, 0.29495, 0.85, 2, 0),
(999435, 0.5205, 1.5, 2, 0),
(999437, 0.13, 1.625, 2, 0),
(999438, 0.7, 3, 2, 0),
(999439, 2, 2.21, 0, 0),
(999441, 1, 3, 2, 0),
(999442, 0.15, 0.25, 2, 0),
(999444, 0.3, 1.5, 2, 0),
(999445, 2.45875, 1.875, 0, 0),
(999447, 0, 0, 2, 0),
(999449, 0.35, 0.35, 0, 0),
(999450, 1, 1, 2, 0),
(999452, 0, 8, 2, 0),
(999453, 0, 0, 2, 0);

COMMIT;
