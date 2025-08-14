import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


import sys
import os
import threading
import time
from tokenize import String
from PyQt5.QtGui import QCloseEvent
from Crypto.Cipher import AES  # 从PyCryptodome库导入AES加密算法
from Crypto.Util.Padding import pad, unpad  # 导入填充和去除填充的工具
from Crypto.Random import get_random_bytes  # 用于生成随机字节序列
import base64  # 用于Base64编码和解码

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.backends import default_backend
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives import hashes
from base64 import b64encode, b64decode

import sys  # 导入系统模块
import os  # 导入操作系统接口模块
from PyQt5 import QtWidgets, QtCore, uic  # 导入PyQt5相关模块
import pyqtgraph as pg  # 导入pyqtgraph绘图库
from PyQt5.QtCore import Qt

from PyQt5.QtGui import QPixmap, QImage  # show picture
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import *
import pyaudio
import serial
import serial.tools.list_ports
import numpy as np
import time
import struct
import threading
from io import StringIO

import cv2


def handle_exception(exc_type, exc_value, exc_traceback):
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return

    logging.critical("Uncaught exception", exc_info=(exc_type, exc_value, exc_traceback))

sys.excepthook = handle_exception
class MyStream(StringIO):
    def __init__(self, textbrowser):
        super().__init__()
        self.textbrowser = textbrowser

    def write(self, text):
        self.textbrowser.moveCursor(self.textbrowser.textCursor().End)
        self.textbrowser.insertPlainText(text)



    # 使用示例：
    #with MyLock() as my_lock:
        # 这段代码在锁被获取的情况下执行
    #    print("Critical section")
    # 离开 with 语句后，锁会自动释放


class MyLock:
    def __init__(self):
        self.lock = threading.Lock()
    def __enter__(self):
        """进入 with 语句时调用"""
        self.lock.acquire()
        return self
    def __exit__(self, exc_type, exc_val, exc_tb):
        """退出 with 语句时调用"""
        self.lock.release()


class MyWindow(QWidget):

    def __init__(self):
        super().__init__()
        self.init_ui()
        self.stream = None  # 将stream设置为类的成员变量

        self.sampling_rate = 7500  # 默认采样率为7500
        self.baud_rate = 115200  # 默认波特率
        self.Picture_quality = 50  # 默认图片压缩质量
        self.Picture_size = 700  # 默认图片尺寸

        try:
            self.p = pyaudio.PyAudio()  # 初始化音频对象
            print("音频设备已成功初始化")
        except OSError as e:
            print(f"音频设备初始化失败: {e}")
            self.p = None

        self.CHUNK = 1024


        self.stream_lock = MyLock()

        try:
            # 初始化 PyAudio 实例
            self.p = pyaudio.PyAudio()

            # 获取并打印音频设备数量
            device_count = self.p.get_device_count()
            print(f"检测到 {device_count} 个音频设备.")

            # 获取默认输入输出设备信息
            default_input_info = self.p.get_default_input_device_info()
            default_output_info = self.p.get_default_output_device_info()

            self.default_input_device_index = default_input_info['index']
            self.default_output_device_index = default_output_info['index']

            print(f"默认输入设备: {default_input_info['name']}, 索引: {self.default_input_device_index}")
            print(f"默认输出设备: {default_output_info['name']}, 索引: {self.default_output_device_index}")

            # 打开音频流
            self.stream = self.p.open(format=pyaudio.paInt16,
                                      channels=1,
                                      rate=self.sampling_rate,
                                      input=True,
                                      output=True,
                                      input_device_index=self.default_input_device_index,
                                      output_device_index=self.default_output_device_index,
                                      frames_per_buffer=self.CHUNK)
            print("音频流已成功打开.")
            """
            # 遍历所有音频设备并打印信息
            for i in range(device_count):
                device_info = self.p.get_device_info_by_index(i)
                print(f"\n设备索引: {i}")
                for key, value in device_info.items():
                    print(f"  {key}: {value}")
            """

        except Exception as e:
            print(f"初始化过程中发生错误: {e}")
            if self.p is not None:
                if self.stream is not None:
                    self.stream.stop_stream()
                    self.stream.close()
                if self.p is not None:
                    self.p.terminate()


        self.is_recording_lock = MyLock()
        self.is_recording = True  # 初始化录音状态为 True

        self.Sampling_rate.setText(str(self.sampling_rate))  # 将采样率显示在屏幕上
        self.Baud_rate.setText(str(self.baud_rate))  # 将波特率显示在屏幕上
        self.ser = None

        self.Serial_connect_flag_lock = MyLock()  # 创建一个锁对象
        self.Serial_connect_flag = False  # 判断串口是否连接的标志位


        self.update_timer = QtCore.QTimer()  # 用于定期更新波形
        self.update_timer.timeout.connect(self.update_waveform)  # 连接定时器到更新波形的方法

        self.data_lock = MyLock()   #波形显示数组数据的锁
        self.data = np.zeros(7500)  # 初始化数据数组

        self.curve_lock = MyLock()  # 波形更新数组锁
        self.curve = self.plot_widget.plot(self.data, pen='g')  # 创建曲线，并设置颜色为蓝色

        self.Serial_use_flag_lock = MyLock()
        self.Serial_use_flag = False  # 串口是否在使用

        self.time_send_flag_lock = MyLock()
        self.time_send_flag = False  # 判断是否定时发送

        self.send_text_lock = MyLock()
        self.send_text = None  # 发送字符串的内容

        self.is_receive_string_lock = MyLock()
        self.is_receive_string = False  # 是否在接收字符串
        self.cap = None  # 连接摄像头
        self.send_vedio_flag_lock = MyLock()
        self.send_vedio_flag = False  # 是否在发送图片
        self.send_frame_flag_lock = MyLock()
        self.send_frame_flag = False
        self.selected_file_path = "无"  # 保存设置的文件路径
        self.receive_file_flag_lock = MyLock()
        self.receive_file_flag = False  # 接收文件标志位
        self.total_bytes_sent = 0  # 接收文件大小
        self.is_receiving = False
        self.is_receiving_lock = MyLock()
        self.receive_vedio_flag_lock = MyLock()
        self.receive_vedio_flag = False  # 是否接收图片
        self.receive_frame_flag_lock = MyLock()
        self.receive_frame_flag = False
        # 打开摄像头

        # 尝试打开摄像头
        self.cap = cv2.VideoCapture(0)

        # 检查摄像头是否成功打开
        if not self.cap.isOpened():
            print("未检测到摄像头")
            self.cap.release()  # 释放可能已分配的资源
            self.cap = None  # 确保 cap 为 None 表示没有打开摄像头
        else:
            print("摄像头已成功打开")

        ##   消息加密处理
        # AES 加密配置
        # self.KEY = get_random_bytes(16)  # 生成一个随机的16字节密钥，也可以自己定义
        # self.IV = get_random_bytes(16)  # 初始化向量也需要16字节
        self.choose_code_flag_lock = MyLock()
        self.choose_code_flag = ""
        # self.KEY = b'1111111100000000'  # 固定的16字节密钥
        # self.IV = b'0000000011111111'  # 固定的16字节初始化向量
        self.buffer = bytearray()  # 用于存储接收到的数据
        self.received_text = ""

        logging.info("初始化完成")

    def init_ui(self):
        basedir = os.path.dirname(os.path.abspath(__file__))
        ui_file_path = os.path.join(basedir, 'test1.ui')
        icon_path = os.path.join(basedir, 'uv.png')

        self.ui = uic.loadUi(ui_file_path)
        self.ui.setWindowTitle("无线紫外光敌我识别通信调试综合系统")
        self.ui.setWindowIcon(QIcon(icon_path))

        # 其他初始化UI部分...
        self.textbrowser = self.ui.textBrowser

        sys.stdout = MyStream(self.textbrowser)

        self.textbrowser.setObjectName("textBrowser")

        # 设置 QTextBrowser 为只读
        self.textbrowser.setReadOnly(True)

        # 禁用上下文菜单，防止用户通过右键菜单编辑文本
        self.textbrowser.setContextMenuPolicy(Qt.NoContextMenu)

        self.Start_recording = self.ui.pushButton_3  # 开始录音按钮
        self.End_recording = self.ui.pushButton_4  # 结束录音按钮
        #####################################################################  _add
        self.Send_string = self.ui.pushButton_m_19  # 发送文字按钮       #######################
        self.Receive_string = self.ui.pushButton_m_5  # 结束文字发送按钮   #########################
        self.End_receive_string = self.ui.pushButton_m_14  ######################
        self.Time_send = self.ui.pushButton_m_11  ######################定时发送
        self.send_pic = self.ui.pushButton_m_7  # 开始视频发送按钮
        self.no_send_pic = self.ui.pushButton_m_6  # 停止视频发送按钮
        self.receive_pic = self.ui.pushButton_m_12  # 开始视频接收按钮
        self.no_receive_pic = self.ui.pushButton_m_13  # 停止视频接收按钮
        self.serial_switch = self.ui.pushButton_m_28

        self.send_file = self.ui.pushButton_m_15  # 发送文件
        self.set_file_path = self.ui.pushButton_m_25  # 选择文件
        self.receive_file = self.ui.pushButton_m_17  # 接收文件
        self.save_file = self.ui.pushButton_m_18  # 保存文件
        self.count_a = self.ui.pushButton_m_27  # 统计a
        ####################################################################################

        self.refresh_button = self.ui.pushButton_11  # 发送按钮
        self.Receive_data = self.ui.pushButton_5  # 接收按钮
        self.Stop_receive = self.ui.pushButton_7  # 停止接收按钮

        self.serial_ports = self.ui.comboBox_2  # 串口选择

        self.Sampling_rate = self.ui.lineEdit  # 采样率

        self.TEXT = self.ui.lineEdit_m_3  # 发送文字的内容

        self.Baud_rate = self.ui.lineEdit_2  # 波特率

        self.picture_quality = self.ui.spinBox_m_1  # 图片压缩设置参数
        self.picture_size = self.ui.spinBox_m_2  # 图片尺寸设置

        self.picture = self.ui.label_m_4
        self.picture.setAlignment(Qt.AlignCenter)  # 居中显示

        self.file_Path = self.ui.label_m_6  # 文件路径显示框

        self.show_line = self.ui.widget_m_2

        self.code_choose = self.ui.comboBox_code  # 加密方式选择

        self.set_file_path.clicked.connect(self.file_path_choose)  # 文件路径设置

        self.Start_recording.clicked.connect(self.startRecording)  # 绑定开始录音的槽函数
        self.End_recording.clicked.connect(self.endRecording)  # 绑定结束录音的槽函数

        ##########################文字发送
        self.Send_string.clicked.connect(self.Sendstring)
        self.Receive_string.clicked.connect(self.Receivestring)
        self.End_receive_string.clicked.connect(self.Endreceivestring)
        self.Time_send.clicked.connect(self.Timesend)

        self.serial_switch.clicked.connect(self.Serial_switch)

        # 视频发送与接收按键与槽函数绑定
        self.send_pic.clicked.connect(self.send_vedio)
        self.no_send_pic.clicked.connect(self.stop_send_vedio)
        self.receive_pic.clicked.connect(self.receive_vedio)
        self.no_receive_pic.clicked.connect(self.stop_receive_vedio)

        self.picture_quality.setRange(1, 100)
        self.picture_quality.setValue(50)
        self.picture_quality.setSingleStep(5)
        self.picture_quality.valueChanged.connect(self.set_picture_quality)  # 绑定图片质量压缩槽函数

        self.picture_size.setRange(1, 700)
        self.picture_size.setValue(700)
        self.picture_size.setSingleStep(50)
        self.picture_size.valueChanged.connect(self.set_picture_size)  # 绑定图片质量压缩槽函数

        ################################################################

        self.send_file.clicked.connect(self.send_File)
        self.receive_file.clicked.connect(self.receive_File)
        self.save_file.clicked.connect(self.save_File)
        self.count_a.clicked.connect(self.count_a_in_file)

        self.Receive_data.clicked.connect(self.receiveData)  # 绑定接收的槽函数

        self.Stop_receive.clicked.connect(self.stopReceive)  # 绑定停止接收的槽函数
        # self.Serial_port.currentIndexChanged.connect(self.serialPort)  # 连接串口选择的槽函数
        self.Sampling_rate.editingFinished.connect(self.samplingRate)  # 连接采样率编辑完成的槽函数
        self.Baud_rate.editingFinished.connect(self.baudRate)  # 连接波特率编辑完成的槽函数

        self.TEXT.editingFinished.connect(self.TEXT_edit)  # 连接发送文本编辑完成的槽函数

        self.refresh_button.clicked.connect(self.refresh_serial_ports)

        self.refresh_serial_ports()

        self.code_choose.currentTextChanged.connect(self.code_form_function)  # 编码方式选择的槽函数

        # 创建一个pyqtgraph的绘图部3
        self.plot_widget = pg.PlotWidget()  # 创建绘图部件
        self.plot_widget.setXRange(0,7500 , padding=0)  # 设置X轴范围
        self.plot_widget.setYRange(-1.2, 1.2, padding=0)  # 设置Y轴范围

        # 为 widget_m_2 设置布局（如果还没有布局）

        if not self.show_line.layout():  # 检查是否已经有布局
            layout = QtWidgets.QVBoxLayout()  # 创建垂直布局
            self.show_line.setLayout(layout)  # 设置布局

        # 将绘图部件放置到 widget_m_2 的位置
        self.show_line.layout().addWidget(self.plot_widget)  # 添加绘图部件到布局中
        # 禁用鼠标拖动和缩放
        self.plot_widget.setMouseEnabled(x=True, y=False)
        self.plot_widget.setMenuEnabled(False)
        self.plot_widget.setAutoPan(False)
        self.plot_widget.enableAutoRange(True, False)
        # 隐藏Y轴
        self.plot_widget.showAxis('left', show=False)
        self.plot_widget.showAxis('bottom', show=False)



        self.code_choose.addItem("NO")
        self.code_choose.addItem("AES")
        self.code_choose.addItem("RSA")

        key_iv_data = self.load_from_file('key_iv.txt')
        self.KEY = key_iv_data[:16]  # 取前16个字节作为密钥，不够补0
        self.IV = key_iv_data[16:32].ljust(16, b'\x00')  # 取接下来的16个字节作为IV，不够补0

        self.private_key = None  # 初始化为空，稍后加载
        self.public_key = None  # 初始化为空，稍后加载
        self.load_public_key()  # 加载公钥
        self.load_private_key()  # 加载私钥

    def refresh_serial_ports(self):
        ports = serial.tools.list_ports.comports()
        self.textbrowser.clear()
        self.serial_ports.clear()

        for port in ports:
            self.serial_ports.addItem(port.device)

    def code_form_function(self, text):

        self.choose_code_flag = text
        print("编解码方式设置为"+text)

    # 采样率设置
    def samplingRate(self):
        self.sampling_rate = int(self.Sampling_rate.text())
        print(f"采样率设置为： {self.sampling_rate}.")


    # 波特率设置
    def baudRate(self):
        self.baud_rate = int(self.Baud_rate.text())
        print(f"波特率设置为： {self.baud_rate}.")

    # 串口进行连接断开的切换开关
    def Serial_switch(self):
        serial_port = self.serial_ports.currentText()
        baud_rate = self.baud_rate
        if not self.Serial_connect_flag:
            print("连接串口中")
            try:
                self.ser = serial.Serial(serial_port, baud_rate, timeout=1)
                print("串口连接成功")
                self.Serial_connect_flag = True
                self.serial_switch.setText("串口开")
                self.serial_switch.setStyleSheet("background-color: red; color: black;")
            except serial.SerialException as e:
                print("串口未打开或未刷新串口：", e)
        else:
            print("关闭串口中")
            if self.ser.close() is None:
                self.Serial_connect_flag = False
                self.Serial_use_flag = False
                print("串口关闭成功")
                # 更改按钮的文本和颜色
                self.serial_switch.setText("串口关")
                self.serial_switch.setStyleSheet("background-color: rgb(243, 243, 243); color: black;")
            else:
                print("串口关闭失败")

    # 发送文本设置
    def TEXT_edit(self):
        with self.time_send_flag_lock:
            self.send_text = str(self.TEXT.text())
            print("文本设置为:" + self.send_text)

    # 13律折线PCM编码
    def quantize_IS(self, x):
        IS = x / 32768 * 2048
        C1 = '1' if IS >= 0 else '0'
        Is = abs(IS)
        # 非均匀量化表
        quantization_ranges = [
            (0, 16, 0, 1),
            (16, 32, 16, 1),
            (32, 64, 32, 2),
            (64, 128, 64, 4),
            (128, 256, 128, 8),
            (256, 512, 256, 16),
            (512, 1024, 512, 32),
            (1024, 2048, 1024, 64)
        ]

        segment_code = None
        for i, (lower, upper, start, interval) in enumerate(quantization_ranges, 1):
            if lower <= Is < upper:
                segment = int((Is - start) / interval)
                segment_code = format(segment, '04b')
                break

        if segment_code is None:
            # 如果没有找到合适的段码，可以抛出异常或设置默认值
            segment_code = '0000'  # 默认值

        # 生成8位PCM码
        PCM_code = f'{C1}{format(i - 1, "03b")}{segment_code}'

        return PCM_code

    # 开始录音
    def startRecording(self):
        try:
            if self.Serial_connect_flag:
                if self.judge_serial_use():
                    with self.is_recording_lock:
                        self.is_recording = True  # 初始化录音状态为 True
                    with self.data_lock:
                        self.data = np.zeros(7500)  # 初始化波形数据数组
                        threading.Thread(target=self.recordAudio).start()  # 在新线程中调用录音函数
                        self.update_timer.start(30)  # 每0.01秒更新一次波形
                else:
                    print("串口未打开...")
        except Exception as e:
            logging.error(f"捕获到一个异常: {e}")


    # 开始录音
    def check_recording_status(self):
        try:
            with self.is_recording_lock:
                return self.is_recording
        except Exception as e:
            logging.error(f"检查标志位错误：{e}")

    def recordAudio(self):
        PA = 0
        try:
            print("发送音频数据...")
            while self.check_recording_status():
                with self.stream_lock:
                    raw_audio_data = self.stream.read(self.CHUNK)  # 采样得到音频原始16位有符号整数字节型数据
                np_data = np.frombuffer(raw_audio_data, dtype=np.int16)  # 将原始字节数据转换为 NumPy 数组（16位有符号整数）
                for x in np_data:
                    PCM_code = self.quantize_IS(x)  # 压缩为PCM码
                    PCM_int = int(PCM_code, 2)  # 转换为十进制整数
                    byte_data = struct.pack('B', PCM_int)  # 打包成1个字节形式进行发送
                    self.ser.write(byte_data)
                    PA += 1
                # 更新波形数据
                with self.data_lock:
                    self.data[:-self.CHUNK] = self.data[self.CHUNK:]  # 向前移动所有数据点
                    self.data[-self.CHUNK:] = np_data / 32768.0  # 将新数据归一化到 [-1, 1] 范围
            print("本次发送的音频数据量：", PA)
            with self.Serial_connect_flag_lock:
                self.Serial_use_flag = False
        except Exception as e:
            logging.error(f"发送子线程错误：{e}")


    def endRecording(self):
        try:
            with self.is_recording_lock:
                self.is_recording = False  # 停止录音
            with self.Serial_connect_flag_lock:
                self.Serial_use_flag = False
            # 清除波形数据
            with self.data_lock:
                self.data = np.zeros(7500)
            with self.curve_lock:
                self.curve.setData(self.data)  # 更新曲线
            self.update_timer.stop()
            print("结束录音发送")
        except Exception as e:
            logging.error(f"停止发送线程错误：{e}")

    def update_waveform(self):
        """ 定期更新波形 """
        if self.is_receiving or self.check_recording_status():
            with self.curve_lock:
                self.curve.setData(self.data)  # 更新曲线

    # PCM解码成原数据
    def decode_PCM(self, PCM_code):
        C1 = int(PCM_code[0])
        C2C3C4 = int(PCM_code[1:4], 2) + 1
        C5C6C7C8 = int(PCM_code[4:], 2)

        # 非均匀量化表
        quantization_ranges = [(0, 16, 0, 1),
                               (16, 32, 16, 1),
                               (32, 64, 32, 2),
                               (64, 128, 64, 4),
                               (128, 256, 128, 8),
                               (256, 512, 256, 16),
                               (512, 1024, 512, 32),
                               (1024, 2048, 1024, 64)]

        for i, (lower, upper, start, interval) in enumerate(quantization_ranges, 1):
            if i == C2C3C4:
                IS = start + interval * C5C6C7C8
                break

        if C1 == 0:
            IS *= -1

        x = IS * 32768 / 2048

        return x


    def receiveData(self):
        if self.Serial_connect_flag:
            if self.judge_serial_use():
                self.receive_thread = threading.Thread(target=self.receivedata)
                self.receive_thread.start()  # 在新线程中调用接收函数
                self.update_timer.start(30)  # 每0.01秒更新一次
        else:
            print("串口未打开")


    def receivedata(self):

        VA = 0
        with self.is_receiving_lock:
            self.is_receiving = True  # 设置接收标记为 True
        print("开始接收音频...")
        try:
            while self.is_receiving:  # 使用标记来控制接收的开始和结束
                if self.ser.in_waiting > 0:  # 检查串口中是否有数据
                    data_byte = self.ser.read(1)  # 读取一个字节数据
                    if data_byte:
                        data_byte1 = bytes([data_byte[0]])  # 将读取到的字节数据转换为 bytes 对象
                    else:
                        print("未接收到数据")
                        continue  # 如果没有数据，跳过本次循环

                    unpacked_data = struct.unpack('b', data_byte1)[0]
                    unsigned_int = unpacked_data & 0xFF
                    binary_str = format(unsigned_int, '08b')
                    manchester_code = self.decode_PCM(binary_str)

                    manchester_code_array = (np.array([manchester_code]))
                    manchester_code_array = manchester_code_array.astype(np.int16)
                    data1 = manchester_code_array.tobytes()

                    VA += 1
                    with self.stream_lock:
                        self.stream.write(data1)
                    # 更新波形数据
                    with self.data_lock:
                        self.data[:-1] = self.data[1:]  # 向前移动所有数据点
                        self.data[-1] = manchester_code / 32768.0  # 将新数据归一化到 [-1, 1] 范围
        except Exception as e:
            logging.error(f"停止接收线程错误：{e}")


        with self.Serial_use_flag_lock:
            self.Serial_use_flag = False
        print("数据接收数量：", VA)

    def stopReceive(self):
        try:
            if self.is_receiving:
                # 停止接收音频数据的逻辑，例如停止线程等
                with self.is_receiving_lock:
                    self.is_receiving = False
                print("音频接收已停止")
            else:
                print("音频接收未启动，无需停止")
        except Exception as e:
            logging.error(f"停止接收音频错误：{e}")
        # 停止定时器
        self.update_timer.stop()

        # 清除波形数据
        with self.data_lock:
            self.data = np.zeros(7500)
        with self.curve_lock:
            self.curve.setData(self.data)  # 更新曲线


    def load_from_file(self, file_path):
        """从指定路径加载密钥和IV"""
        try:
            with open(file_path, 'rb') as file:
                content = file.read()

                # 确保内容至少有16个字节，不够补0
                if len(content) < 16:
                    content = content.ljust(16, b'\x00')

                # 如果总长度小于32字节，确保IV部分也有16字节
                if len(content) < 32:
                    content += b'\x00' * (32 - len(content))
                print("AES:Key and IV loaded successfully.")
                print("Key:b'" + content[0:15].decode('utf-8') + "'")
                print("IV:b'" + content[16:31].decode('utf-8') + "'\r\n")
                return content[:32]  # 返回前32个字节，包含KEY和IV
        except Exception as e:
            print(f"加载密钥或IV时发生错误: {e}")
            return b'\x00' * 32  # 如果出错，返回32个字节的全零数据

    def encrypt_message(self, message):
        """
        使用AES算法加密消息。

        :param message: 要加密的明文字符串
        :return: Base64编码后的加密消息（包含IV）
        """
        cipher = AES.new(self.KEY, AES.MODE_CBC, self.IV)  # 创建AES加密器
        ciphertext = cipher.encrypt(pad(message.encode(), AES.block_size))  # 对消息进行填充并加密
        # 将IV和密文一起编码为base64字符串返回，确保接收端可以正确解密
        return base64.b64encode(self.IV + ciphertext).decode('utf-8')

    def load_public_key(self, file_path="public_key.pem"):
        """从指定路径加载公钥"""
        with open(file_path, "rb") as key_file:
            self.public_key = serialization.load_pem_public_key(
                key_file.read(),
                backend=default_backend()
            )
        print("RSA:Public key loaded successfully.")

    def load_private_key(self, file_path="private_key.pem"):
        """从指定路径加载私钥"""
        with open(file_path, "rb") as key_file:
            self.private_key = serialization.load_pem_private_key(
                key_file.read(),
                password=None,  # 如果私钥没有密码保护
                backend=default_backend()
            )
        print("RSA:Private key loaded successfully.")

    def encrypt_message_rsa(self, message):
        """使用公钥加密消息"""
        if not self.public_key:
            raise ValueError("Public key is not loaded.")

        encrypted_message = self.public_key.encrypt(
            message.encode('utf-8'),
            padding.OAEP(
                mgf=padding.MGF1(algorithm=hashes.SHA256()),
                algorithm=hashes.SHA256(),
                label=None
            )
        )
        return b64encode(encrypted_message).decode('utf-8')  # Base64 编码以便于传输或存储

    def decrypt_message_rsa(self, encrypted_message_base64):
        """使用私钥解密Base64编码的消息"""
        if not self.private_key:
            raise ValueError("Private key is not loaded.")

        try:
            encrypted_message = b64decode(encrypted_message_base64)
            decrypted_message = self.private_key.decrypt(
                encrypted_message,
                padding.OAEP(
                    mgf=padding.MGF1(algorithm=hashes.SHA256()),
                    algorithm=hashes.SHA256(),
                    label=None
                )
            )
            return decrypted_message.decode('utf-8')
        except Exception as e:
            print(f"解密错误: {e}")
            return None



    def Timesend(self):
        if not self.time_send_flag:
            with self.time_send_flag_lock:
                self.time_send_flag = True
                self.Time_send.setStyleSheet("background-color: red; color: black;")
                print("开启定时发送")
        else:
            with self.time_send_flag_lock:
                self.time_send_flag = False
                self.Time_send.setStyleSheet("background-color: rgb(243, 243, 243); color: black;")
                print("关闭定时发送")

    # 进行字符串的发送
    def Sendstring(self):
        print("发送文字")
        if self.Serial_connect_flag:
            if self.judge_serial_use():
                if self.time_send_flag:
                    threading.Thread(target=self.send2).start()  # 在新线程中调用发送函数----定时发送
                else:
                    threading.Thread(target=self.send_t).start()  # 在新线程中发送---发送
        else:
            print("串口未连接")

    # 发送字符串
    def send_t(self):
        text = time.strftime("The time is %Y-%m-%d %H:%M:%S", time.localtime())  # 包括秒信息
        if (self.send_text == None):
            self.send_text = text
        match self.choose_code_flag:
            case "AES":
                encrypted_message = self.encrypt_message(text)
                print(f"Sending encrypted: {encrypted_message}")
                self.ser.write((encrypted_message + '\n').encode())  # 发送加密后的消息，并以换行符结尾
            case "RSA":
                try:
                    encrypted_message = self.encrypt_message_rsa(text)
                    print(f"Sending encrypted: {encrypted_message}")
                    self.ser.write((encrypted_message + '\n').encode())  # 发送加密后的消息，并以换行符结尾
                except ValueError as e:
                    print(e)
            case _:
                for char in text:
                    self.ser.write(char.encode('utf-8'))  # 将字符编码为字节并通过串口发送

        print(f"发送字符: {text}")
        with self.Serial_use_flag_lock:
            self.Serial_use_flag=False

    # 定时发送字符串
    def send2(self):
        while self.time_send_flag == True:
            text = time.strftime("The time is %Y-%m-%d %H:%M:%S", time.localtime())  # 包括秒信息
            if self.send_text is not None and self.send_text is not "":
                text = self.send_text
            match self.choose_code_flag:
                case "AES":
                    encrypted_message = self.encrypt_message(text)
                    print(f"Sending encrypted: {encrypted_message}")
                    self.ser.write((encrypted_message + '\n').encode())  # 发送加密后的消息，并以换行符结尾
                case "RSA":
                    try:
                        encrypted_message = self.encrypt_message_rsa(text)
                        print(f"Sending encrypted: {encrypted_message}")
                        time.sleep(0.01)
                        self.ser.write((encrypted_message + '\n').encode())  # 发送加密后的消息，并以换行符结尾
                    except ValueError as e:
                        print(e)
                case _:
                    for char in text:
                        self.ser.write(char.encode('utf-8'))  # 将字符编码为字节并通过串口发送
            print(f"定时发送字符: {text}")
            time.sleep(20 * self.Picture_quality / 1000)
        with self.Serial_use_flag_lock:
            self.Serial_use_flag = False


    # 接收文本数据，放到一个子线程中运行
    def Receivestring(self):
        print("接收文字线程")
        if self.judge_serial_use():
            if self.Serial_connect_flag:
                self.ser.flushInput()  # 清除输入缓存
                threading.Thread(target=self.rec).start()  # 在新线程中调用接收函数
            else:
                print("串口未连接，请重试")
                with self.Serial_use_flag_lock:
                    self.Serial_use_flag = False
    # 子线程循环接收文本数据

    def decrypt_message(self, encrypted_message):
        """
        使用AES算法解密消息。

        :param encrypted_message: Base64编码的加密消息（包含IV）
        :return: 解密后的明文字符串
        """
        try:
            # 解码base64字符串并分离出IV和密文
            combined = base64.b64decode(encrypted_message.encode('utf-8'))
            iv = combined[:16]  # 提取前16字节作为IV
            ciphertext = combined[16:]  # 剩余部分为密文

            # 创建AES解密器并解密消息
            cipher = AES.new(self.KEY, AES.MODE_CBC, iv)
            plaintext = unpad(cipher.decrypt(ciphertext), AES.block_size)  # 对密文进行解密并去除填充

            return plaintext.decode('utf-8')  # 返回解密后的字符串
        except Exception as e:
            print(f"Error during decryption: {e}")
            return None

    def rec(self):
        print("开始接收文本")
        self.is_receive_string = True  # 设置接收标记为 True
        received_text = ""  # 用于存储接收到的文本数据
        self.ser.reset_input_buffer()  # 清除历史缓存数据
        self.buffer = bytearray()  # 用于累积接收到的数据

        while self.is_receive_string:
            if self.ser.in_waiting > 0:  # 检查串口缓冲区是否有数据
                match self.choose_code_flag.upper():
                    case "AES":
                        try:
                            data = self.ser.read(self.ser.in_waiting)  # 读取串口数据
                            self.buffer.extend(data)
                            # 查找Base64结束标志 '\n' 并处理完整的消息
                            if b'\n' in self.buffer:
                                lines = self.buffer.split(b'\n')
                                for line in lines[:-1]:  # 忽略最后一个可能不完整的行
                                    try:
                                        decrypted_message = self.decrypt_message(line.decode('utf-8', errors='replace'))
                                        if decrypted_message is not None:
                                            received_text += decrypted_message
                                            print(f"解密后接收到的数据: {decrypted_message}")
                                    except Exception as e:
                                        print(f"处理消息时发生错误: {e}")

                                # 更新buffer，保留未完成的行
                                self.buffer = bytearray(lines[-1])

                        except UnicodeDecodeError as e:
                            print(f"解码错误: {e}")
                            # 使用replace方法替换无法解码的字符
                            data = self.ser.read(self.ser.in_waiting).decode('utf-8', errors='replace')
                            print(f"接收到数据 (替换错误字符): {data}")
                            received_text += data
                    case "RSA":
                        try:
                            data = self.ser.read(self.ser.in_waiting)  # 读取串口数据
                            self.buffer.extend(data)
                            # 查找Base64结束标志 '\n' 并处理完整的消息
                            if b'\n' in self.buffer:
                                lines = self.buffer.split(b'\n')
                                for line in lines[:-1]:  # 忽略最后一个可能不完整的行
                                    try:
                                        decrypted_message = self.decrypt_message_rsa(
                                            line.decode('utf-8', errors='replace'))
                                        if decrypted_message is not None:
                                            self.received_text += decrypted_message
                                            print(f"解密后接收到的数据: {decrypted_message}")
                                    except Exception as e:
                                        print(f"处理消息时发生错误: {e}")

                                # 更新buffer，保留未完成的行
                                self.buffer = bytearray(lines[-1])

                        except UnicodeDecodeError as e:
                            print(f"解码错误: {e}")
                            # 使用replace方法替换无法解码的字符
                            data = self.ser.read(self.ser.in_waiting).decode('utf-8', errors='replace')
                            print(f"接收到数据 (替换错误字符): {data}")
                            self.received_text += data

                    case _:
                        try:
                            data = self.ser.read(self.ser.in_waiting).decode('utf-8',errors='replace')  # 读取串口数据并解码为字符串，使用 replace 替换无法解码的字符
                            received_text += data
                            print(f"接收到数据: {data}")
                        except UnicodeDecodeError as e:
                            # 如果解码失败，打印错误信息，并用问号替换错误字符
                            print(f"解码错误: {e}")
                            # 使用replace方法替换无法解码的字符
                            data = self.ser.read(self.ser.in_waiting).decode('utf-8', errors='replace')
                            received_text += data
                            print(f"接收到数据 (替换错误字符): {data}")

        print("停止接收文本数据")

    # 关闭子线程的循环接收文本数据
    def Endreceivestring(self):
        print("停止接收文字")
        with self.is_receive_string_lock:
            self.is_receive_string = False
        with self.Serial_use_flag_lock:
            self.Serial_use_flag = False

    def set_picture_quality(self, value):

        self.Picture_quality = value
        print(f"图片压缩质量设置为{self.Picture_quality}")

    def set_picture_size(self, value):
        self.Picture_size = value
        print(f"图片尺寸设置为{self.Picture_size}")

    def send_vedio(self):
        if self.Serial_connect_flag:  # 串口已连接
           if self.judge_serial_use():       #串口未被占用
                print("开始发送图像")
                if not self.send_vedio_flag:
                    threading.Thread(target=self.send_frame).start()  # 在新线程中调用函数
        else:
            print("串口未连接")

    def send_frame(self):
        with self.send_vedio_flag_lock:
            self.send_vedio_flag = True
        with self.send_frame_flag_lock:
            self.send_frame_flag = True
        while self.send_vedio_flag:
            ret, frame = self.cap.read()
            if not ret:
                print("打开摄像头失败")
                with self.send_vedio_flag_lock:
                    self.send_vedio_flag = False
                return

            while self.send_frame_flag:
                threading.Thread(target=self.process_and_send_frame, args=(frame,)).start()
            time.sleep(0.001)  # 根据需要调整发送频率

    def process_and_send_frame(self, frame):
        with self.send_frame_flag_lock:
            self.send_frame_flag=False
        # 调整图像大小（可选）
        resized_frame = cv2.resize(frame, (self.Picture_size, self.Picture_size), interpolation=cv2.INTER_AREA)

        # 压缩图像
        encode_param = [int(cv2.IMWRITE_JPEG_QUALITY), self.Picture_quality]
        _, buffer = cv2.imencode('.jpg', resized_frame, encode_param)

        # 获取图像数据
        image_data = buffer.tobytes()
        image_data = self.escape_data(image_data)

        # 发送图像数据
        start_marker = b'<START>'
        end_marker = b'<END>'
        self.ser.write(start_marker + image_data + end_marker)
        print(f"Sent image of size: {len(image_data)} quality: {self.Picture_quality}")

        # 解码压缩后的图像数据
        nparr = np.frombuffer(image_data, np.uint8)
        decoded_frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        # 将解码后的图像转换为 RGB 格式
        rgb_image = cv2.cvtColor(decoded_frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb_image.shape
        bytes_per_line = ch * w

        # 显示解码后的图像
        qt_image = QImage(rgb_image.data, w, h, bytes_per_line, QImage.Format_RGB888)
        self.picture.setPixmap(QPixmap.fromImage(qt_image))
        with self.send_frame_flag_lock:
            self.send_frame_flag=True
        if not self.send_vedio_flag_lock:
            print("关闭图像传输")


    def escape_data(self, data):
        # 对数据进行转义处理
        data = data.replace(b'<START>', b'<ESC><S>')
        data = data.replace(b'<END>', b'<ESC><E>')
        data = data.replace(b'<ESC>', b'<ESC><ESC>')
        return data

    def stop_send_vedio(self):
        with self.send_vedio_flag_lock:
            self.send_vedio_flag = False
        with self.Serial_use_flag_lock:
            self.Serial_use_flag=False

    # 循环接收图片数据
    def receive_vedio(self):
        if self.Serial_connect_flag:
            if self.judge_serial_use():  # 串口使用
                if not self.receive_vedio_flag:
                    print("开始接收图像")
                    self.ser.flushInput()  # 清除输入缓存
                    with self.receive_vedio_flag_lock:
                        self.receive_vedio_flag = True
                    threading.Thread(target=self.receive_image_via_serial).start()
        else:
            print("串口未打开，请重试。")

    def receive_image_via_serial(self):
        start_marker = b'<START>'
        end_marker = b'<END>'

        buffer = bytearray()
        while self.receive_vedio_flag:
            data = self.ser.read(1024)
            if data:
                buffer.extend(data)

                while start_marker in buffer and end_marker in buffer:
                    start_index = buffer.find(start_marker)
                    end_index = buffer.find(end_marker)

                    if start_index != -1 and end_index != -1:
                        image_data = buffer[start_index + len(start_marker):end_index]
                        buffer = buffer[end_index + len(end_marker):]

                        image_data = self.unescape_data(image_data)
                        print(f"接收图像大小: {len(image_data)}")
                        np_data = np.frombuffer(image_data, np.uint8)

                        if np_data.size == 0:
                            print("解码后收到空数据")
                            continue

                        try:
                            received_image = cv2.imdecode(np_data, cv2.IMREAD_COLOR)
                            if received_image is None:
                                print("无法解码接收到的图片")
                                continue

                            # 显示图像
                            rgb_image = cv2.cvtColor(received_image, cv2.COLOR_BGR2RGB)
                            h, w, ch = rgb_image.shape
                            bytes_per_line = ch * w
                            qt_image = QImage(rgb_image.data, w, h, bytes_per_line, QImage.Format_RGB888)
                            self.picture.setPixmap(QPixmap.fromImage(qt_image))
                            print("图片显示完成")
                        except cv2.error as e:
                            print(f"OpenCV错误: {e}")


    def unescape_data(self, data):
        start_marker = b'<START>'
        end_marker = b'<END>'
        escape_marker = b'<ESC>'

        data = data.replace(escape_marker + b'ESC', escape_marker)
        data = data.replace(escape_marker + b'START', start_marker)
        data = data.replace(escape_marker + b'END', end_marker)

        return data

    def stop_receive_vedio(self):
        with self.receive_vedio_flag_lock:
            self.receive_vedio_flag = False
        with self.Serial_use_flag_lock:
            self.Serial_use_flag = False
        print("停止接收图像")

    # 文件路径选择
    def file_path_choose(self):
        # 创建并显示文件选择对话框
        print("路径设置")
        options = QFileDialog.Options()
        file_name, _ = QFileDialog.getOpenFileName(self, "选择文件", "", "所有文件 (*);;文本文件 (*.txt)",
                                                   options=options)
        if file_name:
            # 显示选择的文件路径
            self.ui.label_m_6.setText(f"{file_name}")
            self.selected_file_path = file_name
            print(f"选择的文件: {file_name}")

    # 将用户选择的文件内容发送出去
    def send_File(self):
        if self.Serial_connect_flag:
            if self.judge_serial_use():       #串口使用
                if self.judge_file_path():      #路径设置
                    threading.Thread(target=self.send_file_thread).start()
        else:
            print("串口未打开")

    def send_file_thread(self):
        print("开始发送文件.....")
        total_bytes_sent = 0
        try:
            with open(self.selected_file_path, 'rb') as file:  # 以二进制模式打开文件
                print(f"文件发送中，请稍等......")  # 打印本次循环发送的字节数以及总字节数
                while True:
                    file_data = file.read(1024)  # 每次读取 1024 字节
                    if not file_data:
                        break  # 文件读取完毕
                    self.ser.write(file_data)  # 通过串口发送数据
                    bytes_sent = len(file_data)  # 计算发送的字节数
                    total_bytes_sent += bytes_sent  # 累加到总字节数
                    print(f"文件发送中，发送了 {bytes_sent} 字节的数据")

            print(f"文件发送完成，总共发送了 {total_bytes_sent} 字节的数据")
        except Exception as e:
            print(f"发送文件时出错: {e}")
        with self.Serial_use_flag_lock:
            self.Serial_use_flag = False

    # 接收串口数据并将其保存到指定路径的文件中
    def receive_File(self):
        if self.judge_serial_use():  #串口未使用
            if self.judge_file_path():  #路径设置没问题
                if not self.receive_file_flag:  #保证只有一个线程在接收，防止用户多点
                    threading.Thread(target=self.receive_file_thread).start()

    def receive_file_thread(self):
        with self.receive_file_flag_lock:
            self.receive_file_flag = True
        self.total_bytes_sent = 0
        print("开始接收文件.....")
        try:
            with open(self.selected_file_path, 'w', encoding='utf-8',
                      errors='replace') as file:  # 以文本模式打开文件进行写入，设置errors='replace'以替换无法解码的字符
                while self.receive_file_flag:
                    file_data = self.ser.read(1024)  # 从串口接收 1024 字节的数据
                    try:
                        decoded_text = file_data.decode('utf-8', errors='replace')  # 尝试解码数据，并用问号替换无法解码的字符
                        file.write(decoded_text)  # 将解码后的文本写入文件
                    except UnicodeDecodeError as e:
                        # 如果解码失败，打印错误信息，并用问号替换错误字符
                        print(f"解码错误: {e}")
                        # 使用replace方法替换无法解码的字符
                        decoded_text = file_data.decode('utf-8', errors='replace')
                        file.write(decoded_text)
                    bytes_sent = len(file_data)  # 计算发送的字节数
                    print(f"接收了 {bytes_sent} 字节的数据")
                    self.total_bytes_sent += bytes_sent  # 累加到总字节数
                self.Serial_use_flag = False
            if not self.receive_file_flag:
                print(f"文件接收完成，总共接收了 {self.total_bytes_sent} 字节的数据")
                print("文件保存成功!")
        except Exception as e:
            print(f"接收文件时出错: {e}")

    def save_File(self):
        with self.receive_file_flag_lock:
            self.receive_file_flag=False

    def count_a_in_file(self):
        if self.judge_file_path():
            try:
                with open(self.selected_file_path, 'r', encoding='utf-8',errors='replace') as file:  # 打开文件，假设文件编码为 UTF-8
                    content = file.read()  # 读取文件内容
                    send_text = self.send_text.replace('\n', '').replace('\r', '')
                    count = content.count(send_text)  # 统计字符 'a' 的个数
                print(f"文件中包含 {count} 个 '{send_text}'")
                return count
            except Exception as e:
                print(f"处理文件时出错: {e}")
                return 0

    # 判断用户是否设置了路径
    def judge_file_path(self):
        if self.selected_file_path == "":
            print("请选择文件路径后再试..")
            return False
        return True

    # 判断串口是否在使用中
    def judge_serial_use(self):
        if self.Serial_use_flag:
            print("串口使用中，请关闭其他占用项再试...")
            return False
        else:
            with self.Serial_connect_flag_lock:
                self.Serial_use_flag = True
            return True

    def __del__(self):
        logging.info("程序退出")
        # 关闭串口
        try:
            if hasattr(self, 'ser') and isinstance(self.ser, serial.Serial):
                if self.ser.is_open:
                    self.ser.close()
                    if not self.ser.is_open:
                        logging.info("串口关闭成功")
                    else:
                        logging.error("尝试关闭串口但未成功")
                else:
                    logging.info("串口已经是关闭状态")
            else:
                logging.warning("self.ser 未定义或不是有效的 Serial 对象")
        except serial.SerialException as e:
            logging.error(f"关闭串口时发生错误: {e}")
        self.is_recording = False

        if self.stream is not None:
            try:
                self.stream.stop_stream()
                self.stream.close()
                self.stream = None
                logging.info("音频流关闭成功")
            except Exception as e:
                logging.error(f"关闭音频流时发生错误: {e}")


if __name__ == '__main__':
    # 创建应用程序实例
    app = QApplication(sys.argv)
    logging.info("运行程序")
    w = MyWindow()
    # 展示窗口
    w.ui.show()
    sys.exit(app.exec_())  # 使用 sys.exit() 以便程序可以返回正确的退出码
