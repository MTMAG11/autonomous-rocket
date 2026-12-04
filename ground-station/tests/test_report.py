from groundstation.report import load, render, summarize

HEADER = ("time_ms,sample,interval_us,imu_ok,bmp_ok,imu_status,accel_x_g,accel_y_g,accel_z_g,"
          "gyro_x_dps,gyro_y_dps,gyro_z_dps,imu_temp_c,pressure_hpa,bmp_temp_c,altitude_m\n")


def make_log(path):
    rows = []
    for i in range(500):  # 10 s at 50 Hz: boost at 4 s, climb to +100 m
        t = i * 20
        az = 5.0 if 4000 <= t < 5000 else 1.0
        alt = 50.0 + max(0, min(t - 4000, 3000)) / 30
        baro = "" if i == 10 else f"{alt:.2f}"
        rows.append(f"{t},{i},20000,1,1,1,0,0,{az},1,2,3,25,1000,24,{baro}")
    path.write_text(HEADER + "\n".join(rows) + "\n10000,500,200")  # truncated last line


def test_summary(tmp_path):
    p = tmp_path / "2026-12-03_14-00-00.CSV"
    make_log(p)
    s = summarize(*load(p))
    assert s["rows"] == 500 and s["bad_rows"] == 1 and s["baro_missing"] == 1
    assert abs(s["rate"] - 50) < 0.1 and s["gaps"] == 0
    assert abs(s["max_alt"][0] - 100) < 0.1
    assert s["max_acc"][0] == 5.0 and s["boost"] == 4.0
    assert "<svg" in render(p)


def test_rejects_other_csv(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("a,b\n1,2\n")
    try:
        load(p)
    except ValueError:
        return
    raise AssertionError("expected ValueError")
