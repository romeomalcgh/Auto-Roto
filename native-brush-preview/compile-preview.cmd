@echo off
call "%AR_VC%" >nul || exit /b 1
cd /d "%AR_BUILD_ROOT%\native-brush-preview"
cl /nologo /std:c++17 /EHsc /O2 /MT /LD /I"..\sdk\include" plugin-brush-preview.cpp /link user32.lib gdi32.lib /OUT:AutoRotoBrushPreview.ofx
