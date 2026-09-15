#!/usr/bin/env python3
import sys, os, subprocess, datetime, calendar, re

now = datetime.datetime.now()

SAR_ENV = dict(os.environ, LC_ALL="C", S_TIME_FORMAT="ISO")
TOTAL_MEM_KB = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") // 1024

def run_sar(cmd_args, file_path=None):
    if not file_path:
        return subprocess.check_output(['sar'] + cmd_args, env=SAR_ENV, text=True)
    if file_path.endswith('.xz'):
        cmd = f"xzcat '{file_path}' | LC_ALL=C S_TIME_FORMAT=ISO sar {' '.join(cmd_args)} -f -"
        return subprocess.check_output(cmd, env=SAR_ENV, shell=True, text=True)
    return subprocess.check_output(['sar'] + cmd_args + ['-f', file_path], env=SAR_ENV, text=True)

def find_day_file(d_obj):
    ymd = d_obj.strftime('%Y%m%d')
    dd = d_obj.strftime('%d')
    candidates = [
        f'/var/log/sysstat/sa{ymd}',
        f'/var/log/sysstat/sa{dd}',
        f'/var/log/sysstat/sa{ymd}.xz',
        f'/var/log/sysstat/sa{dd}.xz',
    ]
    existing = [c for c in candidates if os.path.exists(c)]
    if not existing:
        return None
    valid = []
    for f in existing:
        base = os.path.basename(f).split('.')[0]
        if len(base) == 10: # saYYYYMMDD
            if base[2:6] == str(d_obj.year) and int(base[6:8]) == d_obj.month and int(base[8:10]) == d_obj.day:
                valid.append(f)
        elif len(base) == 4: # saDD
            if int(base[2:4]) == d_obj.day:
                mtime = datetime.datetime.fromtimestamp(os.path.getmtime(f))
                if abs((d_obj - mtime.date()).days) <= 31:
                    valid.append(f)
    if not valid:
        return None
    return max(valid, key=os.path.getsize)

def parse_sar_output(cpu_raw, ram_raw):
    cpu_dict, ram_dict = {}, {}
    for line in cpu_raw.splitlines():
        parts = line.split()
        if len(parts) >= 8 and ':' in parts[0] and parts[0] != 'Average:' and parts[1] == 'all':
            try:
                cpu_dict[parts[0]] = 100.0 - float(parts[-1])
            except ValueError:
                pass

    avail_idx = None
    for line in ram_raw.splitlines():
        parts = line.split()
        if not parts:
            continue
        if 'kbavail' in parts:
            try:
                avail_idx = parts.index('kbavail')
            except ValueError:
                avail_idx = None
            continue
        if len(parts) >= 6 and ':' in parts[0] and parts[0] != 'Average:':
            try:
                # Real memory calculation based on modern Linux MemAvailable standard (matching htop and Oracle Cloud Console):
                if avail_idx is not None and len(parts) > avail_idx:
                    avail_kb = float(parts[avail_idx])
                    ram_dict[parts[0]] = max(0.0, min(100.0, 100.0 - (avail_kb / TOTAL_MEM_KB * 100.0)))
                else:
                    ram_dict[parts[0]] = float(parts[4])
            except (ValueError, IndexError):
                pass
    return cpu_dict, ram_dict

def get_raw_day_data(d_obj, is_today=False):
    target_file = find_day_file(d_obj)
    if not target_file:
        return {}, {}
    try:
        c_out = run_sar(['-u'], target_file)
        r_out = run_sar(['-r'], target_file)
        cpu_data, ram_data = parse_sar_output(c_out, r_out)
    except Exception:
        return {}, {}

    # One-time timezone migration stitch specifically for 2026-09-14:
    if is_today and d_obj == datetime.date(2026, 9, 14):
        prev_file = find_day_file(datetime.date(2026, 9, 13))
        if prev_file and prev_file != target_file:
            try:
                p_c_out = run_sar(['-u'], prev_file)
                p_r_out = run_sar(['-r'], prev_file)
                p_cpu, p_ram = parse_sar_output(p_c_out, p_r_out)
                for t, val in p_cpu.items():
                    if int(t[:2]) < 3 and t not in cpu_data:
                        cpu_data[t] = val
                for t, val in p_ram.items():
                    if int(t[:2]) < 3 and t not in ram_data:
                        ram_data[t] = val
            except Exception:
                pass

    return cpu_data, ram_data

def format_cell(text, width, color=""):
    padded = f"{text:^{width}}"
    if color:
        return f"{color}{padded}\033[0m"
    return padded

def make_row(col1, col2, col3, col1_w, col2_w=18, col3_w=17, c2="", c3=""):
    c1_str = f"{col1:<{col1_w}}"
    c2_str = format_cell(col2, col2_w, c2)
    c3_str = format_cell(col3, col3_w, c3)
    return f"{c1_str} |{c2_str}|{c3_str}"

def get_bucket_label(t_str, interval):
    h = int(t_str[:2])
    m = int(t_str[3:5])
    if interval == "1m":
        return f"{h:02d}:{m:02d}"
    elif interval == "5m":
        bm = (m // 5) * 5
        return f"{h:02d}:{bm:02d}"
    elif interval == "10m":
        bm = (m // 10) * 10
        return f"{h:02d}:{bm:02d}"
    elif interval == "15m":
        bm = (m // 15) * 15
        return f"{h:02d}:{bm:02d}"
    elif interval == "30m":
        bm = (m // 30) * 30
        return f"{h:02d}:{bm:02d}"
    else: # 1h default
        return f"{h:02d}:00"

def parse_cli_args(args):
    interval = None
    target_date_spec = "today"
    filter_hour = None
    show_all = False
    
    for a in args:
        al = a.lower().strip()
        if al in ("month", "monthly", "-m"):
            return "month", None, None, None
        elif al in ("-h", "--help", "help"):
            return "help", None, None, None
        elif al in ("all", "--all"):
            show_all = True
        elif re.match(r'^(1|5|10|15|30)m(in(ute)?s?)?$', al) or al in ("minutes", "minute", "min"):
            if al in ("minutes", "minute", "min"):
                interval = "1m"
            else:
                interval = re.match(r'^(\d+)m', al).group(1) + "m"
        elif al in ("1h", "hour", "hourly", "hours"):
            interval = "1h"
        elif re.match(r'^\d{1,2}:\d{2}$', al):
            filter_hour = f"{int(al.split(':')[0]):02d}"
        elif al in ("yesterday", "-1"):
            target_date_spec = "yesterday"
        elif al.isdigit():
            target_date_spec = int(al)
        elif re.match(r'^\d{4}-\d{2}-\d{2}$', al):
            target_date_spec = al
        else:
            print(f"Unknown argument: '{a}'. Run 'server-history --help' for options.")
            sys.exit(1)
            
    if filter_hour and not interval:
        interval = "1m"
    if not interval:
        interval = "1h"
        
    return target_date_spec, interval, filter_hour, show_all

# Parse arguments
mode, interval, filter_hour, show_all = parse_cli_args(sys.argv[1:])

if mode == "help":
    print("\033[1;36m=== SERVER-HISTORY USAGE ===\033[0m")
    print("  server-history                 Show today's hourly load (00:00, 01:00...)")
    print("  server-history 1m              Show last 60 minutes with 1-minute breakdown")
    print("  server-history 5m              Show today with 5-minute interval breakdown")
    print("  server-history 10m             Show today with 10-minute interval breakdown")
    print("  server-history 03:00           Show 1-minute breakdown specifically for hour 03:00")
    print("  server-history yesterday [1m|5m|10m]  Show yesterday's load (hourly or with custom interval)")
    print("  server-history <N> [1m|5m|10m]        Show load N days ago (e.g. server-history 3 10m)")
    print("  server-history <YYYY-MM-DD>    Show load for specific date (e.g. server-history 2026-09-10)")
    print("  server-history month           Show daily breakdown and total average for current month")
    print("  server-history 1m all          Show full day with 1-minute breakdown")
    sys.exit(0)

# Monthly view
if mode == "month":
    _, days_in_month = calendar.monthrange(now.year, now.month)
    month_name = now.strftime("%B %Y")
    
    daily_records = []
    for day in range(1, now.day + 1):
        d_obj = datetime.date(now.year, now.month, day)
        is_today = (d_obj == now.date())
        c_data, r_data = get_raw_day_data(d_obj, is_today=is_today)
        if c_data:
            hourly_c = {}
            hourly_r = {}
            for t, cv in c_data.items():
                h = t[:2]
                hourly_c.setdefault(h, []).append(cv)
                if t in r_data:
                    hourly_r.setdefault(h, []).append(r_data[t])
            day_cpu_avg = sum([sum(v)/len(v) for v in hourly_c.values()]) / len(hourly_c)
            day_ram_avg = sum([sum(v)/len(v) for v in hourly_r.values()]) / len(hourly_r) if hourly_r else 0.0
            daily_records.append((f"{day:02d}", day_cpu_avg, day_ram_avg))
        else:
            daily_records.append((f"{day:02d}", None, None))

    print(f"\033[1;36m=== MONTHLY AVERAGE LOAD ({month_name} - {days_in_month} days) ===\033[0m")
    print(make_row("DATE", "AVG CPU", "AVG RAM", col1_w=11))
    print("------------+------------------+-----------------")

    valid_cpu = [x[1] for x in daily_records if x[1] is not None]
    valid_ram = [x[2] for x in daily_records if x[2] is not None]

    if not valid_cpu:
        print("No monthly archive data found for this month.")
        sys.exit(0)
        
    for day_num, c_val, r_val in daily_records:
        date_str = f"{day_num} {now.strftime('%b')}"
        if c_val is not None and r_val is not None:
            c_cpu = "\033[32m" if c_val < 50 else ("\033[33m" if c_val < 80 else "\033[31m")
            c_ram = "\033[32m" if r_val < 70 else ("\033[33m" if r_val < 85 else "\033[31m")
            cpu_str = f"{c_val:5.1f}% used"
            ram_str = f"{r_val:5.1f}% used"
            print(make_row(date_str, cpu_str, ram_str, col1_w=11, c2=c_cpu, c3=c_ram))
        else:
            dim = "\033[2m"
            print(make_row(date_str, "[no data]", "[no data]", col1_w=11, c2=dim, c3=dim))
        
    print("------------+------------------+-----------------")
    all_cpu_avg = sum(valid_cpu) / len(valid_cpu)
    all_ram_avg = sum(valid_ram) / len(valid_ram)
    c_tot_cpu = "\033[1;32m" if all_cpu_avg < 50 else "\033[1;33m"
    c_tot_ram = "\033[1;32m" if all_ram_avg < 70 else "\033[1;33m"
    tot_cpu_str = f"{all_cpu_avg:5.1f}% used"
    tot_ram_str = f"{all_ram_avg:5.1f}% used"
    print(make_row("TOTAL AVG", tot_cpu_str, tot_ram_str, col1_w=11, c2=c_tot_cpu, c3=c_tot_ram))
    print("------------+------------------+-----------------")
    print("\033[2mTip: Run 'server-history --help' to see all available options.\033[0m")
    sys.exit(0)

# Resolve target date
if mode == "today":
    target_date = datetime.date.today()
    day_label = "TODAY"
elif mode == "yesterday":
    target_date = datetime.date.today() - datetime.timedelta(days=1)
    day_label = "YESTERDAY"
elif isinstance(mode, int):
    target_date = datetime.date.today() - datetime.timedelta(days=mode)
    day_label = f"{mode} DAYS AGO" if mode > 1 else "1 DAY AGO"
else:
    target_date = datetime.date.fromisoformat(mode)
    day_offset = (datetime.date.today() - target_date).days
    if day_offset == 0:
        day_label = "TODAY"
    elif day_offset == 1:
        day_label = "YESTERDAY"
    elif day_offset > 1:
        day_label = f"{day_offset} DAYS AGO"
    else:
        day_label = target_date.strftime("%Y-%m-%d")

is_today = (target_date == datetime.date.today())
c_raw, r_raw = get_raw_day_data(target_date, is_today=is_today)

if not c_raw:
    print(f"No recorded data available for {target_date.strftime('%Y-%m-%d')}.")
    sys.exit(0)

filtered_c = {}
filtered_r = {}
for t, v in c_raw.items():
    if filter_hour and not t.startswith(filter_hour + ":"):
        continue
    filtered_c[t] = v
    if t in r_raw:
        filtered_r[t] = r_raw[t]

if interval == "1m" and not filter_hour and is_today and not show_all:
    cutoff_time = (now - datetime.timedelta(minutes=60)).strftime("%H:%M:%S")
    recent_c = {t: v for t, v in filtered_c.items() if t >= cutoff_time}
    if recent_c:
        filtered_c = recent_c
        filtered_r = {t: v for t, v in filtered_r.items() if t >= cutoff_time}
        day_label += " (Last 60 Minutes - 1m interval)"

if filter_hour:
    day_label += f" ({filter_hour}:00 - {filter_hour}:59)"
elif interval != "1h" and not ("Last 60 Minutes" in day_label):
    day_label += f" ({interval} interval)"

day_label += f" [{target_date.strftime('%Y-%m-%d')}]"

buckets = {}
for t, cv in filtered_c.items():
    b_label = get_bucket_label(t, interval)
    buckets.setdefault(b_label, {'c': [], 'r': []})
    buckets[b_label]['c'].append(cv)
    if t in filtered_r:
        buckets[b_label]['r'].append(filtered_r[t])

if not buckets:
    print(f"No recorded data available for the specified range.")
    sys.exit(0)

header_title = f"=== SERVER LOAD HISTORY [{day_label}] ==="
print(f"\033[1;36m{header_title}\033[0m")
print(make_row("TIME", "CPU USAGE", "RAM USAGE", col1_w=8))
print("---------+------------------+-----------------")

for b_label, data in sorted(buckets.items()):
    avg_cpu = sum(data['c']) / len(data['c'])
    avg_ram = sum(data['r']) / len(data['r']) if data['r'] else 0.0

    c_cpu = "\033[32m" if avg_cpu < 50 else ("\033[33m" if avg_cpu < 80 else "\033[31m")
    c_ram = "\033[32m" if avg_ram < 70 else ("\033[33m" if avg_ram < 85 else "\033[31m")

    cpu_str = f"{avg_cpu:5.1f}% used"
    ram_str = f"{avg_ram:5.1f}% used"
    print(make_row(b_label, cpu_str, ram_str, col1_w=8, c2=c_cpu, c3=c_ram))

print("---------+------------------+-----------------")
print("\033[2mTip: Run 'server-history --help' to see all available options.\033[0m")
