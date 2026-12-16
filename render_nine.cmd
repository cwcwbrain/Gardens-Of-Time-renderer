@echo off
cd /d "%~dp0" || exit /b 1
python gardens_renderer.py --scenes data\standalone_nine.csv --scene GatewayToIndia --scene PuppetTheater --scene LunarLanding --scene PrehistoricJungle --scene DayOfTheDead --scene PamukkaleSprings --scene ChineseMarketStall --scene TunnelOfLove --scene PotatoFarm --render --output "%USERPROFILE%\GOT\Nine"
exit /b %errorlevel%
