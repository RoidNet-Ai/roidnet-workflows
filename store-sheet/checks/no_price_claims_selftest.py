"""Self-test for the 2.3.7 caption gate: the old visualschedule copy fires, the new copy passes.

Run from store-sheet/:  python3 checks/no_price_claims_selftest.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sheet import gates as G

OLD_EN = [{'capture': 'welcome_en', 'pill': 'FREE TO START',
           'lines': [[('Free: 30 of 85 routines,', False)],
                     [('228 of 652 cards, 47 of 133 pairs', True)]],
           'sub': "And today's board, at no cost."}]
NEW_EN = [{'capture': 'welcome_en', 'pill': 'START IN A MINUTE',
           'lines': [[('Open a ready routine,', False)], [('or build your own', True)]],
           'sub': 'Morning, school, bath, bedtime and more.'}]
OLD_AR = [{'capture': 'welcome_ar', 'pill': 'ابدأ مجانًا',
           'lines': [[('مجانًا: 30 من 85 جدولًا،', False)],
                     [('228 من 652 بطاقة، 47 من 133 زوجًا', True)]],
           'sub': 'ولوحة اليوم، بلا مقابل.'}]
NEW_AR = [{'capture': 'welcome_ar', 'pill': 'ابدأ في دقيقة',
           'lines': [[('افتح جدولًا جاهزًا', False)], [('أو ابنِ جدولك', True)]],
           'sub': 'الصباح والمدرسة والحمام والنوم وأكثر.'}]

CASES = [
    ('frames en old', 'fire', lambda: G.no_price_claims(OLD_EN, 'en')),
    ('frames en new', 'pass', lambda: G.no_price_claims(NEW_EN, 'en')),
    ('frames ar old', 'fire', lambda: G.no_price_claims(OLD_AR, 'ar')),
    ('frames ar new', 'pass', lambda: G.no_price_claims(NEW_AR, 'ar')),
    ('chips old', 'fire', lambda: G.no_price_claims_in_brand({'brand': {'en': ('App', 'Tag', ['Always free'])}})),
    ('chips new', 'pass', lambda: G.no_price_claims_in_brand({'brand': {'en': ('App', 'Tag', ['On your phone'])}})),
    ('search old', 'fire', lambda: G.no_price_claims_in_brand({'search': {'en': '105 recipes · 40 free · works offline'}})),
    ('search new', 'pass', lambda: G.no_price_claims_in_brand({'search': {'en': '105 recipes · one list · works offline'}})),
    ('ar search old', 'fire', lambda: G.no_price_claims_in_brand({'search': {'ar': '728 سؤالًا للتدريب. 252 سؤالًا مجانيًا عبر غرف المرضى'}})),
    ('ar search new', 'pass', lambda: G.no_price_claims_in_brand({'search': {'ar': '728 سؤالًا للتدريب عبر غرف المرضى'}})),
    ('currency', 'fire', lambda: G.no_price_claims_in_brand({'search': {'en': 'From $2.99 a month'}})),
    ('score is not a claim', 'pass', lambda: G.no_price_claims_in_brand({'search': {'en': '80% to pass · 74% accuracy'}})),
    ('eyes-free is not a claim', 'pass', lambda: G.no_price_claims([{'capture': 'c', 'pill': 'EYES-FREE SESSION', 'lines': [[('A tone, a buzz,', False)]]}], 'en')),
    ('hands-free is not a claim', 'pass', lambda: G.no_price_claims_in_brand({'brand': {'en': ('Trainer', 'Tag', ['hands-free sessions'])}})),
    ('a free trial still fires', 'fire', lambda: G.no_price_claims([{'capture': 'c', 'pill': 'NO ACCOUNT', 'lines': [[('Two weeks free,', False)]]}], 'en')),
    ('free to start fires', 'fire', lambda: G.no_price_claims([{'capture': 'c', 'pill': 'FREE TO START', 'lines': [[('Open a routine,', False)]]}], 'en')),
    ('100% free fires', 'fire', lambda: G.no_price_claims([{'capture': 'c', 'lines': [[('100% free,', False)]]}], 'en')),
    # quitvaping's own name: "free" inside a product name is not an offer
    ('free inside a name passes', 'pass', lambda: G.no_price_claims_in_brand({'brand': {'en': ('Quit Vaping: Vape Free Tracker', 'Timer, savings and craving SOS', [])}})),
    # its Arabic tagline: a savings counter is a feature, not a price claim
    ('savings counter passes', 'pass', lambda: G.no_price_claims_in_brand({'brand': {'ar': ('ترك السجائر الإلكترونية والفيب', 'عدّاد أيام وتوفير المال وطوارئ للرغبة', [])}})),
    ('a saving figure still fires', 'fire', lambda: G.no_price_claims_in_brand({'search': {'ar': 'توفير 20% على الاشتراك'}})),
    ('a name that opens on free fires', 'fire', lambda: G.no_price_claims_in_brand({'brand': {'en': ('Free Wallpapers', 'Tap', [])}})),
]

bad = 0
for label, want, fn in CASES:
    try:
        fn()
        got = 'pass'
    except G.GateError:
        got = 'fire'
    mark = 'ok  ' if got == want else 'FAIL'
    if got != want:
        bad += 1
    print(f'{mark} {label}: want {want}, got {got}')
print('FAILED' if bad else 'all cases behave')
sys.exit(1 if bad else 0)
