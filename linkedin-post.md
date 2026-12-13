# LinkedIn post draft

## Arabic

خلصت درس VLSM في مذاكرة CCNA، وكنت بلخبط بين الـblock size والـusable hosts، فعملت برنامج صغير يصححلي بدل ما أحل كل مرة في الكراسة.

اسمه Smart VLSM Planner، مكتوب بـPython من غير مكتبات خارجية. فيه:

- مخطط VLSM: بدخل الشبكة الأساسية وعدد الأجهزة في كل قسم، وهو يقسمها من الأكبر للأصغر ويطلع الـnetwork والـmask والـrange والـbroadcast، مع تصدير PDF وCSV
- مسائل للتدريب: بيطلع مسألة كاملة بكل المتطلبات، وأنا أكتب الـhosts والـvalid hosts والـgateway وأول وآخر IP والـbroadcast، وهو يصحح كل خانة ويطلع النتيجة والحل لو وقفت
- تدريب Subnetting سريع بأسئلة عشوائية، وبيسجل كل سؤال جربته وإجابتي والإجابة الصح تحت
- محلل IP بيطلع الشبكة والـbroadcast والـmask لأي عنوان
- رسم Topology بيتعمل من التقسيمة اللي مدخلاها في المخطط نفسه: راوتر أساسي وسويتش لكل قسم، وكل وصلة مكتوب عليها الشبكة والـgateway، ولو غيرت الأرقام الرسم بيتغير معاها

المثال اللي في الصور شبكة 192.168.10.0/24 متقسمة على 8 أقسام، استخدمت 188 عنوان من 256.

الكود على GitHub: [حطي اللينك هنا]

#CCNA #Networking #Subnetting #VLSM #Python

## English

I finished the VLSM lesson in my CCNA studies and kept mixing up block size with usable hosts, so I wrote a small program to check my work instead of solving everything on paper.

It is called Smart VLSM Planner. Plain Python, no external libraries. It has:

- A VLSM planner: enter a base network and the hosts each department needs, and it allocates largest-first and shows network, mask, usable range and broadcast, with PDF and CSV export
- Practice problems: it generates a full problem with all requirements stated, I fill in hosts, valid hosts, gateway, first and last usable and broadcast, and it marks every field, gives a score, and shows the solution if I am stuck
- A quick subnetting trainer with random questions, keeping a history of each question, my answer and the correct one
- An IP analyzer for network, broadcast and mask
- A topology drawing generated from the plan typed into the planner: a core router, a switch per department, and each link labelled with its subnet and gateway; change the numbers and the drawing changes with them

The example in the screenshots splits 192.168.10.0/24 across eight departments and uses 188 of the 256 addresses.

Code on GitHub: [your link here]

#CCNA #Networking #Subnetting #VLSM #Python
