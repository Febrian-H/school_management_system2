DROP schema IF EXISTS SchoolManagementSystem;
CREATE DATABASE IF NOT EXISTS SchoolManagementSystem;
USE SchoolManagementSystem;

-- 1. USER MANAGEMENT

CREATE TABLE User (
    UserID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    FirstName VARCHAR(20) NOT NULL,
    LastName VARCHAR(30) NOT NULL,
    Gender VARCHAR(2) NOT NULL,
    Email VARCHAR(255) NOT NULL UNIQUE,
    PasswordHash VARCHAR(255) NOT NULL,
    IsActive BOOLEAN NOT NULL DEFAULT TRUE,

    CONSTRAINT CHK_User_Gender CHECK (Gender IN ('F', 'M', 'NB', 'X'))
);

CREATE TABLE Student (
    UserID INT UNSIGNED UNIQUE NOT NULL,
    StudentNumber CHAR(10) PRIMARY KEY,
    FOREIGN KEY (UserID) REFERENCES User (UserID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE TABLE Teacher (
    UserID INT UNSIGNED UNIQUE NOT NULL,
    TeacherNumber CHAR(10) PRIMARY KEY,
    FOREIGN KEY (UserID) REFERENCES User (UserID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE TABLE Admin (
    UserID INT UNSIGNED UNIQUE NOT NULL,
    AdminNumber CHAR(10) PRIMARY KEY,
    FOREIGN KEY (UserID) REFERENCES User (UserID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE TABLE Guardian (
    UserID INT UNSIGNED UNIQUE NOT NULL,
    GuardianNumber CHAR(10) PRIMARY KEY,
    FOREIGN KEY (UserID) REFERENCES User (UserID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE TABLE StudentGuardian (
    StudentNumber CHAR(10) NOT NULL,
    GuardianNumber CHAR(10) NOT NULL,
    RelationshipType VARCHAR(50),
    IsPrimary BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (StudentNumber, GuardianNumber),

    CONSTRAINT FK_StudentGuardian_Student FOREIGN KEY (StudentNumber) REFERENCES Student (StudentNumber)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    CONSTRAINT FK_StudentGuardian_Guardian FOREIGN KEY (GuardianNumber) REFERENCES Guardian (GuardianNumber)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

-- 2. ACADEMIC STRUCTURE & CLASS MANAGEMENT

CREATE TABLE Subject (
    SubjectID VARCHAR(20) PRIMARY KEY,
    SubjectName VARCHAR(50) NOT NULL,
    IsCore BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE AcademicYear (
    AcademicYearID VARCHAR(20) PRIMARY KEY,
    YearName VARCHAR(50) NOT NULL,
    DateStart DATE NOT NULL,
    DateEnd DATE NOT NULL,
    IsActive BOOLEAN NOT NULL DEFAULT FALSE,

    CONSTRAINT CHK_AcademicYear_Dates CHECK (DateStart < DateEnd)
);

CREATE TABLE Class (
    ClassID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    AcademicYearID VARCHAR(20) NOT NULL,
    HomeroomTeacher CHAR(10) NOT NULL,
    ClassName VARCHAR(50) NOT NULL,
    GradeLevel VARCHAR(2) NOT NULL,

    FOREIGN KEY (AcademicYearID) REFERENCES AcademicYear (AcademicYearID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    FOREIGN KEY (HomeroomTeacher) REFERENCES Teacher (TeacherNumber)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT UQ_Class_Year_Name UNIQUE (AcademicYearID, ClassName),
    CONSTRAINT CHK_Class_GradeLevel CHECK (GradeLevel IN ('1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12'))
);

CREATE TABLE ClassPlacement (
    ClassPlacementID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    StudentID CHAR(10) NOT NULL,
    ClassID INT UNSIGNED NOT NULL,
    Status ENUM('Active', 'Transferred', 'Completed', 'Withdrawn') NOT NULL DEFAULT 'Active',
    DateAssigned DATE NOT NULL,

    FOREIGN KEY (StudentID) REFERENCES Student (StudentNumber)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    FOREIGN KEY (ClassID) REFERENCES Class (ClassID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT UQ_ClassPlacement_Class_Student UNIQUE (ClassID, StudentID)
);

CREATE TABLE Teaching (
    TeachingID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    TeacherID CHAR(10) NOT NULL,
    ClassID INT UNSIGNED NOT NULL,
    SubjectID VARCHAR(20) NOT NULL,

    FOREIGN KEY (TeacherID) REFERENCES Teacher (TeacherNumber)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    FOREIGN KEY (ClassID) REFERENCES Class (ClassID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    FOREIGN KEY (SubjectID) REFERENCES Subject (SubjectID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT UQ_Teaching_Class_Subject UNIQUE (ClassID, SubjectID)
);

CREATE TABLE StudentSubject (
    StudentSubjectID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    ClassPlacementID INT UNSIGNED NOT NULL,
    TeachingID INT UNSIGNED NOT NULL,

    FOREIGN KEY (ClassPlacementID) REFERENCES ClassPlacement (ClassPlacementID)
        ON DELETE CASCADE
        ON UPDATE CASCADE,
    FOREIGN KEY (TeachingID) REFERENCES Teaching (TeachingID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT UQ_StudentSubject UNIQUE (ClassPlacementID, TeachingID)
);

CREATE TABLE Attendance (
    AttendanceID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    ClassPlacementID INT UNSIGNED NOT NULL,
    Status ENUM('Present', 'Late', 'Excused', 'Absent') NOT NULL,
    DateAttended DATE NOT NULL,

    FOREIGN KEY (ClassPlacementID) REFERENCES ClassPlacement (ClassPlacementID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT UQ_Attendance_Placement_Date UNIQUE (ClassPlacementID, DateAttended)
);

CREATE TABLE Timetable (
    TimetableID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    TeachingID INT UNSIGNED NOT NULL,
    Semester ENUM('S1', 'S2') NOT NULL,
    DayOfWeek ENUM('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday') NOT NULL,
    StartTime TIME NOT NULL,
    EndTime TIME NOT NULL,
    Room VARCHAR(30),

    FOREIGN KEY (TeachingID) REFERENCES Teaching (TeachingID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT CHK_Timetable_Time CHECK (StartTime < EndTime),
    CONSTRAINT UQ_Timetable_Teaching_Slot UNIQUE (TeachingID, Semester, DayOfWeek, StartTime)
);

-- 3. TUITION & PAYMENT MANAGEMENT

CREATE TABLE Tuition (
    TuitionID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    ClassPlacementID INT UNSIGNED NOT NULL,
    BillingPeriod VARCHAR(30) NOT NULL,
    AmountDue DECIMAL(10, 2) NOT NULL,
    Status ENUM('Paid', 'Unpaid', 'Not paid in full', 'Overdue') NOT NULL DEFAULT 'Unpaid',
    DateDue DATE NOT NULL,

    FOREIGN KEY (ClassPlacementID) REFERENCES ClassPlacement (ClassPlacementID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT UQ_Tuition_Placement_Period UNIQUE (ClassPlacementID, BillingPeriod)
);

CREATE TABLE Payment (
    PaymentID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    TuitionID INT UNSIGNED NOT NULL,
    GuardianID CHAR(10) NOT NULL,
    AmountPaid DECIMAL(10, 2) NOT NULL,
    Method VARCHAR(50),
    DatePaid DATE NOT NULL,

    FOREIGN KEY (TuitionID) REFERENCES Tuition (TuitionID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    FOREIGN KEY (GuardianID) REFERENCES Guardian (GuardianNumber)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

-- 4. ASSESSMENT, GRADING & REPORT CARDS

CREATE TABLE Assessment (
    AssessmentID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    TeachingID INT UNSIGNED NOT NULL,
    Title VARCHAR(50) NOT NULL,
    Semester VARCHAR(2) NOT NULL,
    Type VARCHAR(30) NOT NULL,
    Weight DECIMAL(5, 2) NOT NULL,
    MaxScore DECIMAL(5, 2) NOT NULL DEFAULT 100.00,
    DateDue DATE,

    FOREIGN KEY (TeachingID) REFERENCES Teaching (TeachingID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT CHK_Assessment_Weight CHECK (Weight > 0 AND Weight <= 100)
);

CREATE TABLE Submission (
    SubmissionID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    AssessmentID INT UNSIGNED NOT NULL,
    ClassPlacementID INT UNSIGNED NOT NULL,
    Status ENUM('Graded', 'Ungraded') NOT NULL DEFAULT 'Ungraded',
    FilePath VARCHAR(255) NULL,
    SubmittedAt DATETIME NULL,

    FOREIGN KEY (AssessmentID) REFERENCES Assessment (AssessmentID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    FOREIGN KEY (ClassPlacementID) REFERENCES ClassPlacement (ClassPlacementID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT UQ_Submission_Assessment_Placement UNIQUE (AssessmentID, ClassPlacementID)
);

CREATE TABLE Grade (
    GradeID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    SubmissionID INT UNSIGNED UNIQUE NOT NULL,
    Score DECIMAL(5, 2) NOT NULL,
    Feedback VARCHAR(1024),
    DateGraded DATE,

    FOREIGN KEY (SubmissionID) REFERENCES Submission (SubmissionID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE
);

CREATE TABLE SemesterGrade (
    SemesterGradeID INT UNSIGNED AUTO_INCREMENT PRIMARY KEY,
    ClassPlacementID INT UNSIGNED NOT NULL,
    TeachingID INT UNSIGNED NOT NULL,
    Semester VARCHAR(2) NOT NULL,
    FinalScore DECIMAL(5, 2) NOT NULL,
    IsFinalized BOOLEAN NOT NULL DEFAULT FALSE,
    OverriddenByAdmin BOOLEAN NOT NULL DEFAULT FALSE,
    UpdatedAt DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,

    FOREIGN KEY (ClassPlacementID) REFERENCES ClassPlacement (ClassPlacementID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,
    FOREIGN KEY (TeachingID) REFERENCES Teaching (TeachingID)
        ON DELETE RESTRICT
        ON UPDATE CASCADE,

    CONSTRAINT UQ_SemesterGrade UNIQUE (ClassPlacementID, TeachingID, Semester)
);
