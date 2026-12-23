USE SchoolManagementSystem;

-- Default password for all seeded demo accounts: password123
-- Hash generated with Werkzeug pbkdf2:sha256

-- 1. USERS & ROLE PROFILES (aligned with SchoolManagementSystem_Normalization.xlsx)

INSERT INTO User (UserID, FirstName, LastName, Gender, Email, PasswordHash, IsActive) VALUES
(1, 'Evelyn', 'Harper', 'F', 'admin@school.edu', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(2, 'Daniel', 'Brooks', 'M', 'd.brooks@school.edu', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(3, 'Priya', 'Nair', 'F', 'p.nair@school.edu', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(4, 'Marcus', 'Reid', 'M', 'm.reid@school.edu', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(5, 'Hannah', 'Sato', 'F', 'h.sato@school.edu', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(6, 'Claire', 'Alvarez', 'F', 'c.alvarez@example.com', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(7, 'David', 'Chen', 'M', 'd.chen@example.com', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(8, 'Grace', 'Okafor', 'F', 'g.okafor@example.com', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(9, 'Maya', 'Alvarez', 'F', 'maya.alvarez@school.edu', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(10, 'Ethan', 'Chen', 'M', 'ethan.chen@school.edu', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(11, 'Noah', 'Okafor', 'M', 'noah.okafor@school.edu', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(12, 'Zoe', 'Okafor', 'F', 'zoe.okafor@school.edu', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(13, 'Lucas', 'Alvarez', 'M', 'lucas.alvarez@school.edu', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(14, 'Sophia', 'Chen', 'F', 'sophia.chen@school.edu', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE),
(15, 'Liam', 'Okafor', 'M', 'liam.okafor@school.edu', 'pbkdf2:sha256:1000000$d9gl4KDvJ2F4ud3x$0a2427911a9fb1412a541ae1e782b9e719bb974b91c8e61e7ad5a4bdc6dc70ff', TRUE);

INSERT INTO Admin (UserID, AdminNumber) VALUES
(1, 'ADM0000001');

INSERT INTO Teacher (UserID, TeacherNumber) VALUES
(2, 'TCH0000001'),
(3, 'TCH0000002'),
(4, 'TCH0000003'),
(5, 'TCH0000004');

INSERT INTO Guardian (UserID, GuardianNumber) VALUES
(6, 'GRD0000001'),
(7, 'GRD0000002'),
(8, 'GRD0000003');

INSERT INTO Student (UserID, StudentNumber) VALUES
(9, 'STU0000001'),
(10, 'STU0000002'),
(11, 'STU0000003'),
(12, 'STU0000004'),
(13, 'STU0000005'),
(14, 'STU0000006'),
(15, 'STU0000007');

INSERT INTO StudentGuardian (StudentNumber, GuardianNumber, RelationshipType, IsPrimary) VALUES
('STU0000001', 'GRD0000001', 'Mother', TRUE),
('STU0000005', 'GRD0000001', 'Mother', TRUE),
('STU0000002', 'GRD0000002', 'Father', TRUE),
('STU0000006', 'GRD0000002', 'Father', TRUE),
('STU0000003', 'GRD0000003', 'Mother', TRUE),
('STU0000004', 'GRD0000003', 'Mother', TRUE),
('STU0000007', 'GRD0000003', 'Aunt', TRUE);

-- 2. ACADEMIC STRUCTURE & CLASS MANAGEMENT

INSERT INTO AcademicYear (AcademicYearID, YearName, DateStart, DateEnd, IsActive) VALUES
('AY2026-2027', '2026/2027', '2026-08-17', '2027-06-11', TRUE),
('AY2027-2028', '2027/2028', '2027-08-16', '2028-06-10', FALSE);

INSERT INTO Subject (SubjectID, SubjectName, IsCore) VALUES
('MATH', 'Mathematics', TRUE),
('SCI', 'Science', TRUE),
('ENG', 'English Language Arts', TRUE),
('CS', 'Computer Science', FALSE),
('ART', 'Visual Arts', FALSE);

INSERT INTO Class (ClassID, AcademicYearID, HomeroomTeacher, ClassName, GradeLevel) VALUES
(1, 'AY2026-2027', 'TCH0000001', 'Grade 9A', '9'),
(2, 'AY2026-2027', 'TCH0000002', 'Grade 10A', '10'),
(3, 'AY2027-2028', 'TCH0000002', 'Grade 10A', '10'),
(4, 'AY2027-2028', 'TCH0000003', 'Grade 11A', '11');

INSERT INTO ClassPlacement (ClassPlacementID, StudentID, ClassID, Status, DateAssigned) VALUES
(1, 'STU0000001', 1, 'Active', '2026-08-17'),
(2, 'STU0000002', 1, 'Active', '2026-08-17'),
(3, 'STU0000003', 1, 'Active', '2026-08-17'),
(4, 'STU0000004', 1, 'Active', '2026-08-17'),
(5, 'STU0000005', 2, 'Active', '2026-08-17'),
(6, 'STU0000006', 2, 'Active', '2026-08-17'),
(7, 'STU0000007', 2, 'Active', '2026-08-17');

INSERT INTO Teaching (TeachingID, TeacherID, ClassID, SubjectID) VALUES
(1, 'TCH0000001', 1, 'MATH'),
(2, 'TCH0000002', 1, 'SCI'),
(3, 'TCH0000003', 1, 'ENG'),
(4, 'TCH0000004', 1, 'CS'),
(5, 'TCH0000001', 2, 'MATH'),
(6, 'TCH0000002', 2, 'SCI'),
(7, 'TCH0000003', 2, 'ENG'),
(8, 'TCH0000004', 2, 'ART');

INSERT INTO StudentSubject (ClassPlacementID, TeachingID) VALUES
(1, 1), (1, 2), (1, 3), (1, 4),
(2, 1), (2, 2), (2, 3), (2, 4),
(3, 1), (3, 2), (3, 3),
(4, 1), (4, 2), (4, 3),
(5, 5), (5, 6), (5, 7), (5, 8),
(6, 5), (6, 6), (6, 7), (6, 8),
(7, 5), (7, 6), (7, 7);

-- 3. ATTENDANCE LOGS

INSERT INTO Attendance (ClassPlacementID, Status, DateAttended) VALUES
(1, 'Present', '2026-10-05'), (2, 'Present', '2026-10-05'), (3, 'Late', '2026-10-05'), (4, 'Present', '2026-10-05'),
(5, 'Present', '2026-10-05'), (6, 'Present', '2026-10-05'), (7, 'Absent', '2026-10-05'),
(1, 'Present', '2026-10-06'), (2, 'Excused', '2026-10-06'), (3, 'Present', '2026-10-06'), (4, 'Present', '2026-10-06'),
(5, 'Late', '2026-10-06'), (6, 'Present', '2026-10-06'), (7, 'Present', '2026-10-06'),
(1, 'Present', '2026-10-07'), (2, 'Present', '2026-10-07'), (3, 'Absent', '2026-10-07'), (4, 'Present', '2026-10-07'),
(5, 'Present', '2026-10-07'), (6, 'Present', '2026-10-07'), (7, 'Excused', '2026-10-07'),
(1, 'Late', '2026-10-08'), (2, 'Present', '2026-10-08'), (3, 'Present', '2026-10-08'), (4, 'Present', '2026-10-08'),
(5, 'Present', '2026-10-08'), (6, 'Present', '2026-10-08'), (7, 'Present', '2026-10-08');

-- 3B. WEEKLY TIMETABLE (PER SEMESTER, AY2026-2027)

INSERT INTO Timetable (TeachingID, Semester, DayOfWeek, StartTime, EndTime, Room) VALUES
-- Semester 1 (S1)
(1, 'S1', 'Monday',    '08:00:00', '09:00:00', 'Room 101'),
(6, 'S1', 'Monday',    '08:00:00', '09:00:00', 'Science Lab'),
(2, 'S1', 'Monday',    '09:15:00', '10:15:00', 'Science Lab'),
(5, 'S1', 'Monday',    '09:15:00', '10:15:00', 'Room 102'),
(3, 'S1', 'Monday',    '10:30:00', '11:30:00', 'Room 101'),
(8, 'S1', 'Monday',    '10:30:00', '11:30:00', 'Art Studio'),
(4, 'S1', 'Tuesday',   '08:00:00', '09:00:00', 'Computer Lab'),
(7, 'S1', 'Tuesday',   '08:00:00', '09:00:00', 'Room 102'),
(1, 'S1', 'Tuesday',   '09:15:00', '10:15:00', 'Room 101'),
(6, 'S1', 'Tuesday',   '09:15:00', '10:15:00', 'Science Lab'),
(2, 'S1', 'Wednesday', '08:00:00', '09:00:00', 'Science Lab'),
(5, 'S1', 'Wednesday', '08:00:00', '09:00:00', 'Room 102'),
(3, 'S1', 'Wednesday', '09:15:00', '10:15:00', 'Room 101'),
(8, 'S1', 'Wednesday', '09:15:00', '10:15:00', 'Art Studio'),
(1, 'S1', 'Thursday',  '08:00:00', '09:00:00', 'Room 101'),
(7, 'S1', 'Thursday',  '08:00:00', '09:00:00', 'Room 102'),
(4, 'S1', 'Thursday',  '09:15:00', '10:15:00', 'Computer Lab'),
(6, 'S1', 'Thursday',  '09:15:00', '10:15:00', 'Science Lab'),
(3, 'S1', 'Friday',    '08:00:00', '09:00:00', 'Room 101'),
(5, 'S1', 'Friday',    '08:00:00', '09:00:00', 'Room 102'),
(2, 'S1', 'Friday',    '09:15:00', '10:15:00', 'Science Lab'),
(7, 'S1', 'Friday',    '09:15:00', '10:15:00', 'Room 102'),
-- Semester 2 (S2)
(2, 'S2', 'Monday',    '08:00:00', '09:00:00', 'Science Lab'),
(5, 'S2', 'Monday',    '08:00:00', '09:00:00', 'Room 102'),
(1, 'S2', 'Monday',    '09:15:00', '10:15:00', 'Room 103'),
(6, 'S2', 'Monday',    '09:15:00', '10:15:00', 'Science Lab'),
(4, 'S2', 'Monday',    '10:30:00', '11:30:00', 'Computer Lab'),
(7, 'S2', 'Monday',    '10:30:00', '11:30:00', 'Room 102'),
(3, 'S2', 'Tuesday',   '08:00:00', '09:00:00', 'Room 103'),
(8, 'S2', 'Tuesday',   '08:00:00', '09:00:00', 'Art Studio'),
(1, 'S2', 'Tuesday',   '09:15:00', '10:15:00', 'Room 103'),
(6, 'S2', 'Tuesday',   '09:15:00', '10:15:00', 'Science Lab'),
(1, 'S2', 'Wednesday', '08:00:00', '09:00:00', 'Room 103'),
(7, 'S2', 'Wednesday', '08:00:00', '09:00:00', 'Room 102'),
(2, 'S2', 'Wednesday', '09:15:00', '10:15:00', 'Science Lab'),
(5, 'S2', 'Wednesday', '09:15:00', '10:15:00', 'Room 102'),
(3, 'S2', 'Thursday',  '08:00:00', '09:00:00', 'Room 103'),
(5, 'S2', 'Thursday',  '08:00:00', '09:00:00', 'Room 102'),
(4, 'S2', 'Thursday',  '09:15:00', '10:15:00', 'Computer Lab'),
(6, 'S2', 'Thursday',  '09:15:00', '10:15:00', 'Science Lab'),
(2, 'S2', 'Friday',    '08:00:00', '09:00:00', 'Science Lab'),
(7, 'S2', 'Friday',    '08:00:00', '09:00:00', 'Room 102'),
(3, 'S2', 'Friday',    '09:15:00', '10:15:00', 'Room 103'),
(8, 'S2', 'Friday',    '09:15:00', '10:15:00', 'Art Studio');

-- 4. ASSESSMENTS, SUBMISSIONS, GRADES & SEMESTER GRADES

INSERT INTO Assessment (AssessmentID, TeachingID, Title, Semester, Type, Weight, MaxScore, DateDue) VALUES
(1, 1, 'Algebra Quiz 1', 'S1', 'Quiz', 20.00, 50.00, '2026-09-18'),
(2, 1, 'Midterm Exam', 'S1', 'Exam', 30.00, 100.00, '2026-10-16'),
(3, 1, 'Semester 1 Math Final', 'S1', 'Exam', 50.00, 100.00, '2026-12-11'),
(4, 2, 'Lab Report 1', 'S1', 'Lab', 40.00, 100.00, '2026-09-25'),
(5, 2, 'Semester 1 Science Exam', 'S1', 'Exam', 60.00, 100.00, '2026-12-12'),
(6, 3, 'Literary Analysis Essay', 'S1', 'Assignment', 40.00, 100.00, '2026-10-02'),
(7, 3, 'Semester 1 English Exam', 'S1', 'Exam', 60.00, 100.00, '2026-12-14'),
(8, 4, 'Python Mini Project', 'S1', 'Project', 50.00, 100.00, '2026-10-20'),
(9, 4, 'CS Practical Exam', 'S1', 'Exam', 50.00, 100.00, '2026-12-15'),
(10, 5, 'Geometry Quiz', 'S1', 'Quiz', 30.00, 100.00, '2026-09-22'),
(11, 5, 'Semester 1 Math Exam', 'S1', 'Exam', 70.00, 100.00, '2026-12-11'),
(12, 6, 'Chemistry Lab', 'S1', 'Lab', 40.00, 100.00, '2026-10-01'),
(13, 6, 'Semester 1 Science Exam', 'S1', 'Exam', 60.00, 100.00, '2026-12-12'),
(14, 7, 'Rhetoric Essay', 'S1', 'Assignment', 45.00, 100.00, '2026-10-09'),
(15, 7, 'Semester 1 English Exam', 'S1', 'Exam', 55.00, 100.00, '2026-12-14'),
(16, 1, 'Quadratic Functions Worksheet', 'S2', 'Assignment', 25.00, 50.00, '2027-02-12'),
(17, 5, 'Trigonometry Problem Set', 'S2', 'Assignment', 30.00, 100.00, '2027-02-15');

INSERT INTO Submission (SubmissionID, AssessmentID, ClassPlacementID, Status, FilePath, SubmittedAt) VALUES
-- Teaching 1 (Grade 9A MATH - S1)
(1, 1, 1, 'Graded', 'https://files.school.edu/submissions/maya-quiz1.pdf', '2026-09-18 09:30:00'),
(2, 1, 2, 'Graded', 'https://files.school.edu/submissions/ethan-quiz1.pdf', '2026-09-18 10:15:00'),
(3, 1, 3, 'Graded', NULL, NULL),
(4, 1, 4, 'Graded', 'https://files.school.edu/submissions/zoe-quiz1.pdf', '2026-09-18 09:05:00'),
(5, 2, 1, 'Graded', NULL, NULL),
(6, 2, 2, 'Graded', NULL, NULL),
(7, 2, 3, 'Graded', NULL, NULL),
(8, 2, 4, 'Graded', NULL, NULL),
(9, 3, 1, 'Graded', NULL, NULL),
(10, 3, 2, 'Graded', NULL, NULL),
(11, 3, 3, 'Graded', NULL, NULL),
(12, 3, 4, 'Graded', NULL, NULL),
-- Teaching 2 (Grade 9A SCI - S1)
(13, 4, 1, 'Graded', 'https://files.school.edu/submissions/maya-lab1.pdf', '2026-09-25 14:10:00'),
(14, 4, 2, 'Graded', 'https://files.school.edu/submissions/ethan-lab1.pdf', '2026-09-25 14:40:00'),
(15, 4, 3, 'Graded', 'https://files.school.edu/submissions/noah-lab1.pdf', '2026-09-25 15:00:00'),
(16, 4, 4, 'Graded', 'https://files.school.edu/submissions/zoe-lab1.pdf', '2026-09-25 13:50:00'),
(17, 5, 1, 'Graded', NULL, NULL),
(18, 5, 2, 'Graded', NULL, NULL),
(19, 5, 3, 'Graded', NULL, NULL),
(20, 5, 4, 'Graded', NULL, NULL),
-- Teaching 3 (Grade 9A ENG - S1)
(21, 6, 1, 'Graded', 'https://files.school.edu/submissions/maya-essay.docx', '2026-10-02 11:20:00'),
(22, 6, 2, 'Graded', 'https://files.school.edu/submissions/ethan-essay.docx', '2026-10-02 11:45:00'),
(23, 6, 3, 'Graded', 'https://files.school.edu/submissions/noah-essay.docx', '2026-10-02 12:10:00'),
(24, 6, 4, 'Graded', 'https://files.school.edu/submissions/zoe-essay.docx', '2026-10-02 10:55:00'),
(25, 7, 1, 'Graded', NULL, NULL),
(26, 7, 2, 'Graded', NULL, NULL),
(27, 7, 3, 'Graded', NULL, NULL),
(28, 7, 4, 'Graded', NULL, NULL),
-- Teaching 4 (Grade 9A CS - S1)
(29, 8, 1, 'Graded', 'https://files.school.edu/submissions/maya-cs-project.zip', '2026-10-20 16:00:00'),
(30, 8, 2, 'Graded', 'https://files.school.edu/submissions/ethan-cs-project.zip', '2026-10-20 16:30:00'),
(31, 9, 1, 'Graded', NULL, NULL),
(32, 9, 2, 'Graded', NULL, NULL),
-- Teaching 5 (Grade 10A MATH - S1)
(33, 10, 5, 'Graded', NULL, NULL),
(34, 10, 6, 'Graded', NULL, NULL),
(35, 10, 7, 'Graded', NULL, NULL),
(36, 11, 5, 'Graded', NULL, NULL),
(37, 11, 6, 'Graded', NULL, NULL),
(38, 11, 7, 'Graded', NULL, NULL),
-- Teaching 6 (Grade 10A SCI - S1)
(39, 12, 5, 'Graded', 'https://files.school.edu/submissions/lucas-chem.pdf', '2026-10-01 13:15:00'),
(40, 12, 6, 'Graded', 'https://files.school.edu/submissions/sophia-chem.pdf', '2026-10-01 13:20:00'),
(41, 12, 7, 'Graded', 'https://files.school.edu/submissions/liam-chem.pdf', '2026-10-01 14:05:00'),
(42, 13, 5, 'Graded', NULL, NULL),
(43, 13, 6, 'Graded', NULL, NULL),
(44, 13, 7, 'Graded', NULL, NULL),
-- Teaching 7 (Grade 10A ENG - S1)
(45, 14, 5, 'Graded', 'https://files.school.edu/submissions/lucas-rhetoric.docx', '2026-10-09 15:00:00'),
(46, 14, 6, 'Graded', 'https://files.school.edu/submissions/sophia-rhetoric.docx', '2026-10-09 15:10:00'),
(47, 14, 7, 'Graded', 'https://files.school.edu/submissions/liam-rhetoric.docx', '2026-10-09 15:45:00'),
(48, 15, 5, 'Graded', NULL, NULL),
(49, 15, 6, 'Graded', NULL, NULL),
(50, 15, 7, 'Graded', NULL, NULL),
-- Teaching 1 (Grade 9A MATH - S2 ungraded sample submission)
(51, 16, 2, 'Ungraded', 'https://files.school.edu/submissions/ethan-quadratics.pdf', '2027-02-10 11:00:00');

INSERT INTO Grade (SubmissionID, Score, Feedback, DateGraded) VALUES
(1, 45.00, 'Strong algebraic setup and clear steps.', '2026-09-20'),
(2, 40.00, 'Good work; review factoring signs.', '2026-09-20'),
(3, 38.00, 'Solid effort on linear equations.', '2026-09-20'),
(4, 48.00, 'Excellent accuracy throughout.', '2026-09-20'),
(5, 90.00, 'Well done on midterm.', '2026-10-18'),
(6, 80.00, 'Good progress.', '2026-10-18'),
(7, 76.00, 'Review word problem translations.', '2026-10-18'),
(8, 94.00, 'Top performance in section.', '2026-10-18'),
(9, 92.00, 'Strong mastery of Semester 1 algebra.', '2026-12-13'),
(10, 84.00, 'Steady improvement on final.', '2026-12-13'),
(11, 80.00, 'Passed all core standards.', '2026-12-13'),
(12, 96.00, 'Outstanding final exam.', '2026-12-13'),
(13, 88.00, 'Clear hypothesis and data table.', '2026-09-27'),
(14, 85.00, 'Accurate measurements.', '2026-09-27'),
(15, 75.00, 'Include error analysis next time.', '2026-09-27'),
(16, 92.00, 'Thorough lab conclusions.', '2026-09-27'),
(17, 90.00, 'Great grasp of cell biology.', '2026-12-14'),
(18, 80.00, 'Good exam performance.', '2026-12-14'),
(19, 78.00, 'Satisfactory mastery.', '2026-12-14'),
(20, 95.00, 'Exemplary exam answers.', '2026-12-14'),
(21, 95.00, 'Insightful thesis and textual evidence.', '2026-10-05'),
(22, 78.00, 'Good arguments; tighten topic sentences.', '2026-10-05'),
(23, 80.00, 'Clear structure and voice.', '2026-10-05'),
(24, 90.00, 'Very persuasive analysis.', '2026-10-05'),
(25, 90.00, 'Strong analytical writing.', '2026-12-16'),
(26, 82.00, 'Improved clarity and citations.', '2026-12-16'),
(27, 85.00, 'Thoughtful responses.', '2026-12-16'),
(28, 92.00, 'Excellent command of literature.', '2026-12-16'),
(29, 96.00, 'Clean functions and helpful tests.', '2026-10-22'),
(30, 88.00, 'Good logic; add edge-case checks.', '2026-10-22'),
(31, 94.00, 'Great problem-solving speed.', '2026-12-16'),
(32, 90.00, 'Solid practical coding.', '2026-12-16'),
(33, 85.00, 'Accurate angle proofs.', '2026-09-24'),
(34, 92.00, 'Clear geometric reasoning.', '2026-09-24'),
(35, 74.00, 'Practice congruence postulates.', '2026-09-24'),
(36, 88.00, 'Strong Semester 1 exam.', '2026-12-13'),
(37, 94.00, 'Consistent excellence.', '2026-12-13'),
(38, 78.00, 'Good improvement on final.', '2026-12-13'),
(39, 84.00, 'Balanced equations neatly.', '2026-10-03'),
(40, 95.00, 'Detailed stoichiometry work.', '2026-10-03'),
(41, 80.00, 'Good lab safety and notes.', '2026-10-03'),
(42, 86.00, 'Strong chemistry exam.', '2026-12-14'),
(43, 92.00, 'Excellent analytical accuracy.', '2026-12-14'),
(44, 82.00, 'Solid understanding.', '2026-12-14'),
(45, 80.00, 'Effective rhetorical examples.', '2026-10-12'),
(46, 90.00, 'Compelling voice and flow.', '2026-10-12'),
(47, 76.00, 'Develop counterarguments further.', '2026-10-12'),
(48, 84.00, 'Well-organized exam essays.', '2026-12-16'),
(49, 92.00, 'Outstanding synthesis.', '2026-12-16'),
(50, 80.00, 'Good effort on final.', '2026-12-16');

INSERT INTO SemesterGrade (ClassPlacementID, TeachingID, Semester, FinalScore, IsFinalized, OverriddenByAdmin) VALUES
(1, 1, 'S1', 91.00, TRUE, FALSE),
(2, 1, 'S1', 82.00, TRUE, FALSE),
(3, 1, 'S1', 78.00, TRUE, FALSE),
(4, 1, 'S1', 95.40, TRUE, FALSE),
(1, 2, 'S1', 89.20, TRUE, FALSE),
(2, 2, 'S1', 82.00, TRUE, FALSE),
(3, 2, 'S1', 76.80, TRUE, FALSE),
(4, 2, 'S1', 93.80, TRUE, FALSE),
(1, 3, 'S1', 92.00, TRUE, FALSE),
(2, 3, 'S1', 80.40, TRUE, FALSE),
(3, 3, 'S1', 83.00, TRUE, FALSE),
(4, 3, 'S1', 91.20, TRUE, FALSE),
(1, 4, 'S1', 95.00, TRUE, FALSE),
(2, 4, 'S1', 89.00, TRUE, FALSE),
(5, 5, 'S1', 87.10, TRUE, FALSE),
(6, 5, 'S1', 93.40, TRUE, FALSE),
(7, 5, 'S1', 76.80, TRUE, FALSE),
(5, 6, 'S1', 85.20, TRUE, FALSE),
(6, 6, 'S1', 93.20, TRUE, FALSE),
(7, 6, 'S1', 81.20, TRUE, FALSE),
(5, 7, 'S1', 82.20, TRUE, FALSE),
(6, 7, 'S1', 91.10, TRUE, FALSE),
(7, 7, 'S1', 78.20, TRUE, FALSE);

-- 5. TUITION & PAYMENTS

INSERT INTO Tuition (TuitionID, ClassPlacementID, BillingPeriod, AmountDue, Status, DateDue) VALUES
(1, 1, '2026-2027 Fall Term', 2500.00, 'Paid', '2026-09-01'),
(2, 1, '2026-2027 Spring Term', 2500.00, 'Not paid in full', '2027-01-15'),
(3, 2, '2026-2027 Fall Term', 2500.00, 'Paid', '2026-09-01'),
(4, 3, '2026-2027 Fall Term', 2500.00, 'Overdue', '2026-09-01'),
(5, 4, '2026-2027 Fall Term', 2500.00, 'Not paid in full', '2026-09-01'),
(6, 5, '2026-2027 Fall Term', 2700.00, 'Paid', '2026-09-01'),
(7, 5, '2026-2027 Spring Term', 2700.00, 'Unpaid', '2027-01-15'),
(8, 6, '2026-2027 Fall Term', 2700.00, 'Paid', '2026-09-01'),
(9, 7, '2026-2027 Fall Term', 2700.00, 'Unpaid', '2027-01-15');

INSERT INTO Payment (TuitionID, GuardianID, AmountPaid, Method, DatePaid) VALUES
(1, 'GRD0000001', 2500.00, 'Bank Transfer', '2026-08-25'),
(2, 'GRD0000001', 1000.00, 'Credit Card', '2026-12-01'),
(3, 'GRD0000002', 2500.00, 'Bank Transfer', '2026-08-28'),
(5, 'GRD0000003', 1500.00, 'Check', '2026-09-02'),
(6, 'GRD0000001', 2700.00, 'Bank Transfer', '2026-08-25'),
(8, 'GRD0000002', 2700.00, 'Credit Card', '2026-08-29');
