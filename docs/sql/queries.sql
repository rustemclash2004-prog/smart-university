-- Справочные SQL-запросы (PostgreSQL). Выполняются после `alembic upgrade head` и `python -m app.seed`.

-- ===== SELECT: простые выборки (1-4) =====
-- 1. Все лаборатории
SELECT id, name, room_number FROM laboratories ORDER BY name;
-- 2. Доступное для брони оборудование
SELECT e.id, e.name FROM equipment e LEFT JOIN equipment_statuses s ON s.id = e.status_id WHERE s.is_bookable IS NOT FALSE ORDER BY e.name;
-- 3. Ожидающие подтверждения заявки, ближайшие первыми
SELECT id, user_id, equipment_id, start_time, end_time FROM reservations WHERE status = 'pending' ORDER BY start_time;
-- 4. Брони на ближайшие 7 дней
SELECT * FROM reservations WHERE start_time BETWEEN now() AND now() + interval '7 days' AND status IN ('pending', 'approved');

-- ===== JOIN (5-10) =====
-- 5. Брони с названием оборудования и email автора
SELECT r.id, e.name AS equipment, u.email, r.start_time, r.end_time, r.status
FROM reservations r JOIN equipment e ON e.id = r.equipment_id JOIN users u ON u.id = r.user_id ORDER BY r.start_time;
-- 6. Оборудование с лабораторией и состоянием
SELECT e.name, l.name AS laboratory, l.room_number, s.name AS state
FROM equipment e LEFT JOIN laboratories l ON l.id = e.lab_id LEFT JOIN equipment_statuses s ON s.id = e.status_id;
-- 7. Ответственные за лаборатории (M:N)
SELECT l.name, u.email FROM laboratories l JOIN laboratory_managers m ON m.laboratory_id = l.id JOIN users u ON u.id = m.user_id;
-- 8. Плановое обслуживание с оборудованием и автором записи
SELECT m.start_time, m.end_time, e.name, u.email AS created_by FROM maintenance m JOIN equipment e ON e.id = m.equipment_id LEFT JOIN users u ON u.id = m.created_by;
-- 9. Уведомления с получателями
SELECT n.created_at, u.email, n.message FROM notifications n JOIN users u ON u.id = n.user_id ORDER BY n.created_at DESC;
-- 10. Пользователи с профилями (1:1)
SELECT u.email, u.role, p.full_name, p.department FROM users u LEFT JOIN user_profiles p ON p.user_id = u.id;

-- ===== Агрегаты (11-14) =====
-- 11. Число броней по статусам
SELECT status, COUNT(*) AS total FROM reservations GROUP BY status ORDER BY total DESC;
-- 12. Часы использования и загрузка оборудования (подтверждённые брони)
SELECT e.name, COUNT(r.id) AS reservations, ROUND(SUM(EXTRACT(EPOCH FROM (r.end_time - r.start_time)) / 3600)::numeric, 2) AS hours
FROM equipment e LEFT JOIN reservations r ON r.equipment_id = e.id AND r.status = 'approved' GROUP BY e.id, e.name ORDER BY hours DESC NULLS LAST;
-- 13. Самые активные пользователи (больше 1 брони)
SELECT u.email, COUNT(*) AS reservations FROM reservations r JOIN users u ON u.id = r.user_id GROUP BY u.email HAVING COUNT(*) > 1 ORDER BY reservations DESC;
-- 14. Оборудование по лабораториям
SELECT l.name, COUNT(e.id) AS equipment_count FROM laboratories l LEFT JOIN equipment e ON e.lab_id = l.id GROUP BY l.name;

-- ===== Подзапросы и проверки (15-16) =====
-- 15. Оборудование, свободное на интервал (как в GET /equipment/available)
SELECT e.id, e.name FROM equipment e
WHERE NOT EXISTS (SELECT 1 FROM reservations r WHERE r.equipment_id = e.id AND r.status IN ('pending', 'approved') AND r.start_time < :end AND r.end_time > :start)
  AND NOT EXISTS (SELECT 1 FROM maintenance m WHERE m.equipment_id = e.id AND m.start_time < :end AND m.end_time > :start);
-- 16. Поиск существующих пересечений (должен возвращать 0 строк)
SELECT a.id, b.id FROM reservations a JOIN reservations b ON a.equipment_id = b.equipment_id AND a.id < b.id
WHERE a.status IN ('pending', 'approved') AND b.status IN ('pending', 'approved') AND a.start_time < b.end_time AND b.start_time < a.end_time;
