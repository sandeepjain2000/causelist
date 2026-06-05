@echo off
echo Attempting to download Court 9 causelist...
echo.

REM Try different URL patterns
set DATE1=01042026
set DATE2=01-04-2026
set DATE3=01/04/2026

echo Trying URL pattern 1...
curl -L "https://hcraj.nic.in/hcraj/PDF_CauseList/jaipur/Court9_%DATE1%.pdf" -o downloads/court9_attempt1.pdf

echo Trying URL pattern 2...
curl -L "https://hcraj.nic.in/hcraj/causelist_jaipur.php?date=%DATE2%&court=9" -o downloads/court9_attempt2.pdf

echo Trying URL pattern 3...
curl -L "https://rajasthanhighcourt.ecourts.gov.in/jaipur/causelist/%DATE3%/court9" -o downloads/court9_attempt3.pdf

echo.
echo Download attempts completed. Check the 'downloads' folder.
pause
