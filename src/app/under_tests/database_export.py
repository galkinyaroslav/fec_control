"""
CSV Export Module for FEC Control Application

This module provides functions to export aggregated statistical data to CSV format,
following the required structure with FEC number, firmware, calibration capacitance,
input voltages, signal amplitudes means and RMS values, no signal means and RMS values
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple
import numpy as np
import csv
from openpyxl import load_workbook
from app.logic.data_structure.factory import NWaveForm
from app.logic.data_structure.fw_0x64040800 import get_int_data
from app.logic.data_structure.processor import FirmwareProcessor0x23040400, FirmwareProcessor0x24040800
from app.logic.sampa_fit import SampaFit


def quick_identify_firmware(data: Path, event: int = -1):
    """
    Quick identification using length of data header
    second option: validation method
    """
    with open(data, 'r') as f:
        header = get_int_data(f.readline().split())
        print(len(header))
        if len(header) == 768:
            return "0x23040400"
        elif len(header) == 778:
            return "0x24040800"
        else:
            return None

    # candidates = [
    #     ("0x24040800", FirmwareProcessor0x24040800),
    #     ("0x23040400", FirmwareProcessor0x23040400)
    # ]
    #
    # for firmware_ver, proc_class in candidates:
    #     try:
    #         processor = proc_class(data, firmware_ver, event)
    #         if processor.validate():  # If validation succeeds | Calling Raise before switching
    #             return firmware_ver
    #     except:
    #         continue  # Try next processor
    #
    # raise ValueError("No compatible firmware processor found")


def journal_status(status: str):
    """
    Возвращает:
      - None, если есть 'OK'
      - 'FAIL', если есть 'FAIL' или 'RT' или строка пустая/пробелы
      - list[int], если есть 'CH' с перечнем каналов
    """
    if status is None:
        return "SKIP"

    s = status.strip()
    if not s:
        return "SKIP"

    # Нормализуем к верхнему регистру
    up = s.upper()

    # Если явно есть OK — сразу прекращаем
    if "OK" in up:
        return None

    # Если есть FAIL или RT — флаг
    if "FAIL" in up or " RT" in up or up.startswith("RT"):
        # можно вернуть другую метку, если удобнее
        return "SKIP"

    # Ищем куски вида 'CH ...' среди частей, разделённых '/'
    parts = [p.strip() for p in up.split("/") if p.strip()]
    ch_channels: list[int] = []

    for part in parts:
        if not part.startswith("CH"):
            continue

        # Убираем 'CH' и возможные пробелы после него
        rest = part[2:].strip()

        if not rest:
            continue

        # rest может быть:
        # '2', '3', '5,6,8', '38-42', '4,43-45', '2,5-7,10'
        for token in rest.split(","):
            token = token.strip()
            if not token:
                continue

            # Диапазон '38-42'
            if "-" in token:
                start_str, end_str = token.split("-", 1)
                start_str, end_str = start_str.strip(), end_str.strip()
                if start_str and end_str and start_str.isdigit() and end_str.isdigit():
                    start = int(start_str)
                    end = int(end_str)
                    if start <= end:
                        ch_channels.extend(range(start, end + 1))
                    else:
                        ch_channels.extend(range(end, start + 1))
                # если плохо распарсилось — просто пропускаем
            else:
                # Одиночный номер '2'
                if token.isdigit():
                    ch_channels.append(int(token))

    if ch_channels:
        # Убираем дубликаты и сортируем
        ch_channels = sorted(set(ch_channels))
        return ch_channels

    # Если дошли сюда: ни OK, ни CH, но есть строка → считаем как FAIL/флаг
    return "SKIP"


def journal_get(path, card_number: int, sheet_name=None):
    """
    path: путь к .xlsx
    card_number: номер карты (1..1800)
    sheet_name: имя листа (если None — активный лист)

    Возвращает:
      - None, если статус OK
      - 'FAIL', если FAIL/RT/пусто
      - list[int] — если есть CH
    """
    wb = load_workbook(path, data_only=True)
    ws = wb[sheet_name] if sheet_name is not None else wb.active

    # Номер строки: первая строка — заголовок, дальше карты по порядку
    row_idx = 1 + card_number  # карта 1 -> строка 2, карта 2 -> строка 3 и т.д.

    # Колонка D — 4, колонка E — 5 (1-based индекс столбца)
    card_id_cell = ws.cell(row=row_idx, column=4)
    status_cell = ws.cell(row=row_idx, column=5)

    card_id = card_id_cell.value
    status = status_cell.value

    # Можно при желании проверить, что card_id совпадает с card_number
    if card_id != card_number:
        raise ValueError(f"В строке {row_idx} ожидается карта {card_number}, а найдено {card_id}")

    return journal_status(status)



def aggregate(directory: Path, journal_path:Path, subdir_name="rms_pedestal") -> Dict[str, Dict[str, bool]]:

    vin = [0.1, 0.2, 0.02, 0.3, 0.03, 0.4, 0.04, 0.5, 0.05, 0.6, 0.07,  0.08, 0.09, 0.15, 0.25, 0.35, 0.45, 0.46, 0.47, 0.48, 0.49, 0.51, 0.52, 0.53, 0.54, 0.55, 0.56, 0.57, 0.58, 0.59, 2.0]
    vin.sort()

    firm = Path("")
    data_mean = [0] * 64
    data_rms = [0] * 64
    amplitudes = [[0 for _ in range(64)] for _ in range(len(vin))]
    amplitudes_rms = [[0 for _ in range(64)] for _ in range(len(vin))]

    results = {}

    # List of capacitance directories to check
    cdet_list = ["0pF", "10pF", "20pF", "40pF"]

    # Get all run directories in the base directory
    run_dirs = [d for d in Path(directory).iterdir() if d.is_dir()]

    for run_dir in run_dirs:
        card = run_dir.name # card number
        try:
            ccard = int(card)
        except ValueError:
            continue
        flag = journal_get(journal_path, ccard)
        if flag == "SKIP":
            # пропускаем карту полностью
            continue
        else:
            # flag — список битых каналов или  None
            ok = flag

        for cdet in cdet_list:
            cdet_path = run_dir / cdet

            if cdet_path.exists():
                # Look for the rms_pedestal subdirectory anywhere within the cdet_path
                rms_pedestal_dirs = list(cdet_path.rglob(subdir_name))
                
                # Check if any of the rms_pedestal directories contain files
                has_rms_data = False
                for rms_dir in rms_pedestal_dirs:
                    if rms_dir.exists() and any(rms_dir.rglob('*.txt')):  # Check if any txt files exist in rms_dir
                        has_rms_data = True
                        break
                
                # Check if gain path exists and contains both even and odd files
                has_gain_data = False
                has_odd_files = False
                has_even_files = False

                gain_path = cdet_path / "gain"
                if gain_path.exists():
                    # Check for odd and even files in gain path
                    for file_path in gain_path.rglob('*.txt'):
                        if file_path.is_file():
                            filename = file_path.name.lower()
                            if 'odd' in filename:
                                has_odd_files = True
                            if 'even' in filename:
                                has_even_files = True
                            
                            # Stop checking if we already found both types
                            if has_odd_files and has_even_files:
                                break
                
                has_gain_data = has_odd_files and has_even_files
                
                # Skip this cdet if neither rms nor gain data is available with required conditions
                if not has_rms_data or not has_gain_data:
                    continue
                
                # Process RMS data if available
                for rms_dir in rms_pedestal_dirs:
                    # RMS data pull
                    for file_path in rms_dir.rglob('*.txt'):
                        if file_path.is_file():
                            try:
                                firm = quick_identify_firmware(Path(file_path))
                                nwdata = NWaveForm(data=Path(file_path), firmware=firm)
                                data_mean = nwdata.mean.tolist()
                                data_rms = nwdata.rms.tolist()

                            except  Exception as e:
                                print(f"Error processing file {file_path}, while taking pedestal data: {e}")
                                continue

                # Process gain data if available
                if gain_path.exists() and has_gain_data:
                    for file_path in gain_path.rglob('*.txt'):
                        if file_path.is_file():
                            # amplitude pull data
                            try:
                                # firm = quick_identify_firmware(Path(file_path))
                                ampdata = NWaveForm(data=Path(file_path), firmware=firm)


                                # Extract voltage value from filename
                                filename = file_path.name
                                voltage_val = None
                                for v in vin:
                                    v_str = f"{v}V"
                                    if v_str in filename:
                                        voltage_val = v
                                        break

                                if voltage_val is not None:
                                    # Find index of voltage in vin array
                                    v_idx = vin.index(voltage_val)

                                    if 'odd' in filename.lower():
                                        # For odd files, populate odd channels (1, 3, 5, ... 63)
                                        for ch in range(1, 64, 2):
                                            try:
                                                amps = []
                                                for event in range(ampdata.data.shape[0]):
                                                    y = ampdata.data[event][ch]
                                                    x = np.arange(len(y))
                                                    sampa = SampaFit(x, y)
                                                    amps.append(sampa.amplitude)
                                                amplitudes[v_idx][ch] = np.mean(amps)
                                                amplitudes_rms[v_idx][ch] = np.std(amps)
                                            except ValueError:
                                                continue

                                    elif 'even' in filename.lower():
                                        # For even files, populate even channels (0, 2, 4, ... 62)
                                        for ch in range(0, 64, 2):
                                            try:
                                                amps = []
                                                for event in range(ampdata.data.shape[0]):
                                                    y = ampdata.data[event][ch]
                                                    x = np.arange(len(y))
                                                    sampa = SampaFit(x, y)
                                                    amps.append(sampa.amplitude)
                                                amplitudes[v_idx][ch] = np.mean(amps)
                                                amplitudes_rms[v_idx][ch] = np.std(amps)
                                            except ValueError:
                                                continue

                            except Exception as e:
                                print(f"Error processing file {file_path}, while taking  amplitude: {e}")
                                continue


                # Convert cdet string like "10pF" to just the number (e.g., 10)
                cdet_num = int(cdet.replace('pF', '')) if cdet != "0pF" else 0

                if card not in results:
                    results[card] = {}

                results[card][cdet_num] = {
                    'firmware': firm,
                    'ccal' : '2pF',
                    'vin' : vin,
                    'amplitudes': amplitudes,
                    'amplitudes_rms': amplitudes_rms,
                    'data_mean': data_mean,
                    'data_rms': data_rms,
                    'ok' : ok
                }

    return results


def export(cards, save_dir, split=False):
    """
    Экспортирует структуру:
    cards = {
        "390": {
            0: {
                "firmware": "0x24040800",
                "ccal": "2pF",
                "vin": [...],
                "amplitudes": [[...64...], [...64...], ...],
                "amplitudes_rms": [[...64...], [...64...], ...],
                "data_mean": [...64...],
                "data_rms": [...64...],
                "ok": [...],  # список битых каналов, например [1, 5, 12] или []
            },
            10: {...},
            20: {...},
            40: {...},
        }
    }

    split=False:
        - data_metrics.csv     -> все cdet
        - vin_scan.csv         -> все cdet

    split=True:
        - data_metrics.csv     -> только cdet == 0
        - vin_scan.csv         -> только cdet == 0
        - data_metrics_extra.csv -> все cdet != 0
        - vin_scan_extra.csv     -> все cdet != 0
    """

    save_path = Path(save_dir)
    save_path.mkdir(parents=True, exist_ok=True)

    def _normalize_bad_channels(ok_value):
        if ok_value is None:
            return set()
        if isinstance(ok_value, (list, tuple, set)):
            return set(ok_value)
        raise ValueError(
            f"Поле 'ok' должно быть списком/кортежем/множеством или None, получено: {type(ok_value)}"
        )

    def _write_data_metrics(file_path, include_fn):
        with file_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow([
                "card_id",
                "firmware",
                "cdet",
                "ccal",
                "ch",
                "data_mean",
                "data_rms",
                "bad_channel",
            ])

            for card_id, cdet_map in cards.items():
                for cdet, item in cdet_map.items():
                    if not include_fn(cdet):
                        continue

                    firmware = item.get("firmware")
                    ccal = item.get("ccal")
                    data_mean = item.get("data_mean", [])
                    data_rms = item.get("data_rms", [])
                    bad_channels = _normalize_bad_channels(item.get("ok", []))

                    if len(data_mean) != len(data_rms):
                        raise ValueError(
                            f"card_id={card_id}, cdet={cdet}: "
                            f"len(data_mean)={len(data_mean)} != len(data_rms)={len(data_rms)}"
                        )

                    for ch, (mean_val, rms_val) in enumerate(zip(data_mean, data_rms)):
                        bad_mark = True if ch in bad_channels else None
                        w.writerow([
                            card_id,
                            firmware,
                            cdet,
                            ccal,
                            ch,
                            mean_val,
                            rms_val,
                            bad_mark,
                        ])

    def _write_vin_scan(file_path, include_fn):
        with file_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow([
                "card_id",
                "firmware",
                "cdet",
                "ccal",
                "vin",
                "ch",
                "amplitude",
                "amplitude_rms",
            ])

            for card_id, cdet_map in cards.items():
                for cdet, item in cdet_map.items():
                    if not include_fn(cdet):
                        continue

                    firmware = item.get("firmware")
                    ccal = item.get("ccal")
                    vin = item.get("vin", [])
                    amplitudes = item.get("amplitudes", [])
                    amplitudes_rms = item.get("amplitudes_rms", [])

                    if not (len(vin) == len(amplitudes) == len(amplitudes_rms)):
                        raise ValueError(
                            f"card_id={card_id}, cdet={cdet}: "
                            f"len(vin)={len(vin)}, "
                            f"len(amplitudes)={len(amplitudes)}, "
                            f"len(amplitudes_rms)={len(amplitudes_rms)} "
                            f"must be equal"
                        )

                    for vin_val, amp_arr, amp_rms_arr in zip(vin, amplitudes, amplitudes_rms):
                        if len(amp_arr) != len(amp_rms_arr):
                            raise ValueError(
                                f"card_id={card_id}, cdet={cdet}, vin={vin_val}: "
                                f"len(amp_arr)={len(amp_arr)} != len(amp_rms_arr)={len(amp_rms_arr)}"
                            )

                        for ch, (amp_val, amp_rms_val) in enumerate(zip(amp_arr, amp_rms_arr)):
                            w.writerow([
                                card_id,
                                firmware,
                                cdet,
                                ccal,
                                vin_val,
                                ch,
                                amp_val,
                                amp_rms_val,
                            ])

    created_files = []

    if not split:
        data_main = save_path / "data_metrics.csv"
        vin_main = save_path / "vin_scan.csv"

        _write_data_metrics(data_main, include_fn=lambda cdet: True)
        _write_vin_scan(vin_main, include_fn=lambda cdet: True)

        created_files.extend([str(data_main), str(vin_main)])

    else:
        data_main = save_path / "data_metrics.csv"
        vin_main = save_path / "vin_scan.csv"
        data_extra = save_path / "data_metrics_extra.csv"
        vin_extra = save_path / "vin_scan_extra.csv"

        _write_data_metrics(data_main, include_fn=lambda cdet: cdet == 0)
        _write_vin_scan(vin_main, include_fn=lambda cdet: cdet == 0)
        _write_data_metrics(data_extra, include_fn=lambda cdet: cdet != 0)
        _write_vin_scan(vin_extra, include_fn=lambda cdet: cdet != 0)

        created_files.extend([
            str(data_main),
            str(vin_main),
            str(data_extra),
            str(vin_extra),
        ])

    return created_files


def interface(base_directory: Path, output_dir: Path, journal_dir: Path) -> None:

    print(f"Processing directory: {base_directory}")
    print("This may take a while depending on the size of your data...")

    # print(check_directory(Path(base_directory)))

    export(aggregate(base_directory, journal_dir), output_dir, split=True)

    print("Export completed!")


if __name__ == "__main__":
    # Example usage
    import sys
    
    if len(sys.argv) > 1:
        database_dir = sys.argv[1]
        output_dir = sys.argv[2]
        journal_dir = sys.argv[3]
    else:
        # Default to a common data directory structure
        database_dir = Path(r'C:\Users\ichichin\PycharmProjects\fec_control\src\data\runs')  # Adjust this path as needed
        output_dir = Path(r'/temp')
        journal_dir = Path(r'/temp/STATUS FEC TESTING.xlsx')

    interface(database_dir, output_dir, journal_dir)