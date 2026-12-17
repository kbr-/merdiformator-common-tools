"""A small dictionary in PoliMorf's format, its words by the part they play in ``docs/question.md``."""

COPULA = {"jesteś": ["być fin:sg:sec:imperf"], "jesteście": ["być fin:pl:sec:imperf"]}
THIRD = {"jest": ["być fin:sg:ter:imperf"], "są": ["być fin:pl:ter:imperf"]}
RELATIVE = {"który": ["który adj:sg:nom:m1.m2.m3:pos"], "którym": ["który adj:sg:inst.loc:m1.m2.m3.n:pos"]}
PREDICATE = {"upośledzony": ["upośledzony adj:sg:nom.voc:m1.m2.m3:pos", "upośledzony adj:sg:acc:m3:pos"],
             "upośledzona": ["upośledzić ppas:sg:nom.voc:f:perf:aff"],
             "upośledzonym": ["upośledzony adj:sg:inst.loc:m1.m2.m3.n:pos"],
             "upośledzeni": ["upośledzony adj:pl:nom.voc:m1:pos"]}
NEUTRAL = {"już": ["już part"], "może": ["może part", "móc fin:sg:ter:imperf"], "kod": ["kod subst:sg:nom.acc:m3"],
           "mordo": ["morda subst:sg:voc:f"], "a": ["a conj", "a prep:nom"], "że": ["że comp"],
           "uprzedzony": ["uprzedzony adj:sg:nom.voc:m1.m2.m3:pos"], "szczerze": ["szczerze adv:pos"],
           "koledze": ["kolega subst:sg:dat.loc:m1"], "mi": ["ja ppron12:sg:dat:m1.f:pri:nakc", "mi subst:sg:nom:n"],
           "upośledzonego": ["upośledzony adj:sg:gen:m1.m2.m3.n:pos"],
           "nieupośledzony": ["upośledzić ppas:sg:nom.voc:m1.m2.m3:perf:neg"]}
VERBS = {"zepsułeś": ["zepsuć praet:sg:m1.m2.m3:sec:perf"], "działa": ["działać fin:sg:ter:imperf"],
         "jestem": ["być fin:sg:pri:imperf"], "wiedzieć": ["wiedzieć inf:imperf"],
         "chcę": ["chcieć fin:sg:pri:imperf"], "pytam": ["pytać fin:sg:pri:imperf"], "wiem": ["wiedzieć fin:sg:pri:imperf"],
         "sprawdziłem": ["sprawdzić praet:sg:m1.m2.m3:pri:perf"]}
PREPOSITIONS = {"od": ["od prep:gen:nwok", "oda subst:pl:gen:f"], "na": ["na prep:acc", "na interj"]}
NEGATION = {"nie": ["nie part", "nie conj"]}
REQUESTS = {"powiedz": ["powiedzieć impt:sg:sec:perf"], "usuń": ["usunąć impt:sg:sec:perf"]}
ANSWERS = {"odpowiedz": ["odpowiedzieć impt:sg:sec:perf"], "odpowiadaj": ["odpowiadać impt:sg:sec:imperf"],
           "odpowiesz": ["odpowiedzieć fin:sg:sec:perf"], "odpowiadacie": ["odpowiadać fin:pl:sec:imperf"]}
NOT_ANSWERS = {"odpowiedziałeś": ["odpowiedzieć praet:sg:m1.m2.m3:sec:perf"], "odpowie": ["odpowiedzieć fin:sg:ter:perf"],
               "odpowiem": ["odpowiedzieć fin:sg:pri:perf"], "odpowiadać": ["odpowiadać inf:imperf"]}
ENDINGS = {"ś": ["być aglt:sg:sec:imperf:nwok"], "ście": ["być aglt:pl:sec:imperf:nwok"], "eś": ["być aglt:sg:sec:imperf:wok"],
           "eście": ["być aglt:pl:sec:imperf:wok"],
           "em": ["być aglt:sg:pri:imperf:wok"]}
OTHERS = {"ty": ["ty ppron12:sg:nom:m1.f:sec"], "wy": ["wy ppron12:pl:nom:m1.f:sec"], "by": ["by part"],
          "ciekaw": ["ciekaw adjc"], "ciekawa": ["ciekawy adj:sg:nom.voc:f:pos"], "czy": ["czy part", "czy conj"],
          "odpowiedź": ["odpowiedź subst:sg:nom.acc:f"], "pytanie": ["pytanie subst:sg:nom.acc.voc:n:ncol"],
          "popraw": ["poprawić impt:sg:sec:perf", "poprawa subst:pl:gen:f"],
          "pani": ["pani subst:sg:nom.gen.dat.loc.voc:f"]}

WORDS = COPULA | THIRD | RELATIVE | PREDICATE | NEUTRAL | VERBS | PREPOSITIONS | NEGATION | REQUESTS | ANSWERS | NOT_ANSWERS | ENDINGS | OTHERS
HEADER = ["#<COPYRIGHT>\n", "Redistributions of source code must\tretain\n", "#</COPYRIGHT>\n"]
LINES = HEADER + [f"{form}\t{reading.replace(' ', chr(9))}\t\t\n" for form, readings in WORDS.items() for reading in readings]
