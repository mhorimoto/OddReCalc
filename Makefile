all: /usr/local/bin/OddReCalc /usr/local/etc/uecs/OddReCalc.cfg

install: /usr/local/bin/OddReCalc /usr/local/etc/uecs/OddReCalc.cfg

/usr/local/bin/OddReCalc: OddReCalc.py
	install OddReCalc.py /usr/local/bin/OddReCalc

/usr/local/etc/uecs/OddReCalc.cfg: OddReCalc.cfg
	cp OddReCalc.cfg /usr/local/etc/uecs/OddReCalc.cfg

