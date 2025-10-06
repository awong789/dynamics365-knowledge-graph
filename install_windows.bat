@echo off
echo Installing D365 Knowledge Graph Construction dependencies on Windows...

echo.
echo 1. Upgrading pip and core tools...
python -m pip install --upgrade pip setuptools wheel

echo.
echo 2. Installing essential packages with pre-built wheels only...
pip install --only-binary=all python-dotenv click loguru tqdm requests msal

echo.
echo 3. Installing packages that may need compilation (with fallbacks)...
pip install --prefer-binary pydantic pydantic-settings aiohttp azure-identity neo4j fastapi uvicorn || (
    echo Some packages failed, trying with relaxed constraints...
    pip install "pydantic>=1.10" "aiohttp>=3.7" "azure-identity>=1.8" "neo4j>=4.4" "fastapi>=0.80" "uvicorn>=0.15"
)

echo.
echo 4. Installing data processing packages (optional - may take a few minutes)...
pip install pandas numpy pyarrow || (
    echo Data processing packages failed - will use JSON format instead of Parquet
    echo This is okay, the system will work fine with JSON files
)

echo.
echo 5. Installing development dependencies (optional)...
pip install pytest pytest-asyncio black flake8 || echo Development tools installation failed - not critical

echo.
echo 6. Verifying core installation...
python -c "import msal, requests, click, loguru; print('✓ Core packages imported successfully')" || (
    echo Core package verification failed
    pause
    exit /b 1
)

echo.
echo 7. Testing optional packages...
python -c "try: import pandas, numpy; print('✓ Data processing packages available - will use Parquet format'); except: print('ℹ Data processing packages not available - will use JSON format')"

echo.
echo Installation complete! You can now run: python -m src.cli --help
echo.
echo If some packages failed to install, that's okay - the system will adapt automatically.
pause