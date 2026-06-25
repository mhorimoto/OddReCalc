#! /usr/bin/env python3

import socket
import time
from datetime import datetime
import xml.etree.ElementTree as ET
import csv
import os

# --- 設定 ---
UECS_PORT = 16520
BUFFER_SIZE = 4096
CONFIG_FILE = "/usr/local/etc/uecs/OddReCalc.cfg"  # ファイルAのパス
BROADCAST_IP = "192.168.121.255"

def get_local_ip():
    """
    自局のアクティブなローカルIPアドレスを取得する
    """
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        # 8.8.8.8（Google DNS）のポート80へ接続を試みる
        # UDPはコネクションレスなので，実際にパケットは送信されず安全です
        s.connect(("8.8.8.8", 80))
        # ソケットに割り当てられた自身のIPアドレスを取得
        ip = s.getsockname()[0]
    except Exception:
        # ネットワークに繋がっていない等のエラー時はループバックを返す
        ip = "127.0.0.1"
    finally:
        s.close()
    return ip

def load_targets(filepath):
    """CFGファイルからターゲット設定を読み込む"""
    targets = []
    if not os.path.exists(filepath):
        print(f"設定ファイルが見つかりません: {filepath}")
        return targets

    with open(filepath, mode='r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            targets.append({
                "ROOM": row["ROOM"].strip(),
                "REGION": row["REGION"].strip(),
                "ORDER": row["ORDER"].strip(),
                "PRIORITY": row["PRIORITY"].strip(),
                "CCMTYPE": row["CCMTYPE"].strip(),
                "CAST_CCMTYPE": row["CAST_CCMTYPE"].strip(),
                "INTERVAL": int(row["INTERVAL"].strip()),
                "OFFSET_VALUE": None,
                "LAST_BLOCK": -1
            })
    return targets

def main():
    # --- 設定ファイルの読み込み ---
    targets = load_targets(CONFIG_FILE)
    if not targets:
        print("有効なターゲット設定がないため，プログラムを終了します．")
        return
        
    print(f"{len(targets)}件のターゲット設定を読み込みました．")

    # --- 受信用ソケットの準備 ---
    recv_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    recv_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    recv_sock.bind(('', UECS_PORT))

    # --- 送信用ソケットの準備 ---
    send_sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    send_sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)

    print("UECS OddReCalc Gateway Started.")

    while True:
        try:
            # UDPパケットの受信待ち
            data, addr = recv_sock.recvfrom(BUFFER_SIZE)
            xml_data = data.decode('utf-8', errors='ignore')

            # XMLのパース
            root = ET.fromstring(xml_data)

            if root.tag != 'UECS':
                continue
                
            ccm_data = root.find('DATA')
            if ccm_data is None:
                continue

            # 電文から属性と値を取得
            t_type = ccm_data.get('type')
            t_room = ccm_data.get('room')
            t_region = ccm_data.get('region')
            t_order = ccm_data.get('order')
            t_value_str = ccm_data.text

            if t_value_str is None:
                continue
            
            try:
                current_value = float(t_value_str)
            except ValueError:
                continue

            # --- 読み込んだターゲット条件と照合 ---
            for target in targets:
                if (target["CCMTYPE"] == t_type and
                    target["ROOM"] == t_room and
                    target["REGION"] == t_region and
                    target["ORDER"] == t_order):
                    
                    interval = target["INTERVAL"]
                    
                    # 現在時刻からのリセットタイミング判定
                    now = datetime.now()
                    seconds_since_midnight = now.hour * 3600 + now.minute * 60 + now.second
                    current_block = seconds_since_midnight // interval
                    
                    # 初回起動時，またはインターバルを跨いだ時
                    if target["LAST_BLOCK"] != current_block:
                        target["OFFSET_VALUE"] = current_value
                        target["LAST_BLOCK"] = current_block
                        print(f"[{now.strftime('%H:%M:%S')}] リセット処理 (ROOM:{t_room}, REGION:{t_region}): オフセットを {current_value}L に更新")
                    
                    # 積算値の計算（現在値 - オフセット値）
                    calc_value = current_value - target["OFFSET_VALUE"]
                    cast_type = target["CAST_CCMTYPE"]
                    prio = target["PRIORITY"]
                    my_ip = get_local_ip()
                    
                    # --- 再キャスト（送信）用のXML構築 ---
                    send_xml = (
                        f'<?xml version="1.0"?>'
                        f'<UECS ver="1.00-E10">'
                        f'<DATA type="{cast_type}" room="{t_room}" region="{t_region}" order="{t_order}" priority="{prio}">{calc_value:.1f}</DATA>'
                        f'<IP>{my_ip}</IP>'
                        f'</UECS>'
                    )
                    
                    # ブロードキャスト送信
                    send_sock.sendto(send_xml.encode('utf-8'), (BROADCAST_IP, UECS_PORT))
                    
                    print(f"[{now.strftime('%H:%M:%S')}] 受信({t_type} {t_room}-{t_region}): {current_value:.1f} -> 送信({cast_type}): {calc_value:.1f}")

        except ET.ParseError:
            pass
        except Exception as e:
            print(f"Error: {e}")

if __name__ == '__main__':
    main()
