# -*- coding: utf-8 -*-
import io
import os
import time
import copy
import types
import fcntl
import socket
import struct
from picamera2 import Picamera2,Preview
from picamera2.encoders import JpegEncoder
from picamera2.outputs import FileOutput
from picamera2.encoders import Quality
from threading import Condition
import threading
from Led import *
from Servo import *
from Thread import *
from Buzzer import *
from Control import *
from ADS7830 import *
from Ultrasonic import *
from Command import COMMAND as cmd
from PoseStream import POSE_STREAM_PORT, PoseStream
from pose_snapshot import build_pose_snapshot

class StreamingOutput(io.BufferedIOBase):
    def __init__(self):
        self.frame = None
        self.condition = Condition()

    def write(self, buf):
        with self.condition:
            self.frame = buf
            self.condition.notify_all()

class Server:
    def __init__(self):
        
        self.tcp_flag=False
        #self.led=Led()
        self.servo=Servo()
        self.adc=ADS7830()
        self.buzzer=Buzzer()
        self.control=Control()
        self.sonic=Ultrasonic()
        self.control.Thread_conditiona.start()
        self.battery_voltage=[8.4,8.4,8.4,8.4,8.4]
        self.ignore_low_battery = False
        self.head_angle = 90
        self.pose_stream = None
    def get_interface_ip(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        return socket.inet_ntoa(fcntl.ioctl(s.fileno(),
                                            0x8915,
                                            struct.pack('256s',b'wlan0'[:15])
                                            )[20:24])
    def turn_on_server(self):
        #ip adress
        HOST=self.get_interface_ip()
        #Port 8001 for video transmission
        self.server_socket = socket.socket()
        self.server_socket.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEPORT,1)
        self.server_socket.bind((HOST, 8001))              
        self.server_socket.listen(1)
        
        #Port 5001 is used for instruction sending and receiving
        self.server_socket1 = socket.socket()
        self.server_socket1.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEPORT,1)
        self.server_socket1.bind((HOST, 5001))
        self.server_socket1.listen(1)
        self._start_pose_stream()

    def turn_off_server(self):
        for name in ("connection", "connection1", "server_socket", "server_socket1"):
            connection = getattr(self, name, None)
            if connection is not None:
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except (OSError, AttributeError):
                    pass
                try:
                    connection.close()
                except OSError:
                    pass
        self._stop_pose_stream()
    
    def reset_server(self):
        self.turn_off_server()
        self.turn_on_server()
        self.video=threading.Thread(target=self.transmission_video)
        self.instruction=threading.Thread(target=self.receive_instruction)
        self.video.start()
        self.instruction.start()
    def collect_pose_state(self):
        imu = self.control.imu
        updated = bool(getattr(imu, "updated", False))
        state = types.SimpleNamespace(
            point=copy.deepcopy(self.control.point),
            angle=copy.deepcopy(self.control.angle),
            height=self.control.height,
            relax_flag=self.control.relax_flag,
            move_flag=self.control.move_flag,
            head_angle=self.head_angle,
            imu_updated=updated,
        )
        if updated:
            state.imu_roll = imu.roll
            state.imu_pitch = imu.pitch
            state.imu_yaw = imu.yaw
        return state
    def _publish_pose_loop(self):
        while self.pose_stream is not None and self.pose_stream.running:
            try:
                self.pose_stream.publish(build_pose_snapshot(self.collect_pose_state()))
            except Exception:
                pass
            time.sleep(0.1)
    def _start_pose_stream(self):
        if self.pose_stream is not None and self.pose_stream.running:
            return
        try:
            self.pose_stream = PoseStream(host="0.0.0.0", port=POSE_STREAM_PORT)
            self.pose_stream.start()
            self._pose_thread = threading.Thread(
                target=self._publish_pose_loop, daemon=True
            )
            self._pose_thread.start()
        except OSError as error:
            print("Pose stream not started: " + str(error))
            self.pose_stream = None
    def _stop_pose_stream(self):
        stream = self.pose_stream
        self.pose_stream = None
        if stream is not None:
            stream.stop()
    def send_data(self,connect,data):
        try:
            connect.send(data.encode('utf-8'))
            #print("send",data)
        except Exception as e:
            print(e)
    def transmission_video(self):
        try:
            self.connection,self.client_address = self.server_socket.accept()
            self.connection=self.connection.makefile('wb')
        except:
            pass
        self.server_socket.close()
        print ("socket video connected ... ")
        try:
            camera = Picamera2()
            camera.configure(camera.create_video_configuration(main={"size": (400, 300)}))
        except RuntimeError as error:
            print ("Camera unavailable; video disabled: " + str(error))
            try:
                self.connection.close()
            except Exception:
                pass
            return
        output = StreamingOutput()
        encoder = JpegEncoder(q=95)
        camera.start_recording(encoder, FileOutput(output),quality=Quality.VERY_HIGH) 
        while True:
            with output.condition:
                output.condition.wait()
                frame = output.frame
            try:                
                lenFrame = len(output.frame) 
                #print("output .length:",lenFrame)
                lengthBin = struct.pack('<I', lenFrame)
                self.connection.write(lengthBin)
                self.connection.write(frame)
            except Exception as e:
                camera.stop_recording()
                camera.close()
                print ("End transmit ... " )
                break

    def measuring_voltage(self,connect):
        try:
            for i in range(5):
                self.battery_voltage[i]=round(self.adc.power(0),2)
            command=cmd.CMD_POWER+'#'+str(max(self.battery_voltage))+"\n"
            self.send_data(connect,command)
            self.sednRelaxFlag()
            self.battery_reminder()
        except Exception as e:
            print(e)
            
    def battery_reminder(self):
        return
    def sednRelaxFlag(self):
        if self.control.move_flag!=2:
            command=cmd.CMD_RELAX+"#"+str(self.control.move_flag)+"\n"
            self.send_data(self.connection1,command)
            self.control.move_flag= 2  
                  
    def receive_instruction(self):
        try:
            self.connection1,self.client_address1 = self.server_socket1.accept()
            print ("Client connection successful !")
        except:
            print ("Client connect failed")
        self.server_socket1.close()
        while True:
            try:
                allData=self.connection1.recv(1024).decode('utf-8')
                #print(allData)
            except:
                if self.tcp_flag:
                    if max(self.battery_voltage) > 6.4:
                        self.reset_server()
                    break
                else:
                    break
            
            if allData=="" and self.tcp_flag:
                self.reset_server()
                break
            else:
                cmdArray=allData.split('\n')
                #print(cmdArray)
                if cmdArray[-1] !="":
                    cmdArray==cmdArray[:-1]
            
            for oneCmd in cmdArray:
                data=oneCmd.split("#")
                if data==None or data[0]=='':
                    continue
                elif cmd.CMD_BUZZER in data:
                    self.buzzer.run(data[1])
                elif cmd.CMD_LED in data:
                    try:
                        stop_thread(thread_led)
                    except:
                        pass
                    thread_led=threading.Thread(target=self.led.light,args=(data,))
                    thread_led.start()   
                elif cmd.CMD_LED_MOD in data:
                    try:
                        stop_thread(thread_led)
                    except:
                        pass
                    thread_led=threading.Thread(target=self.led.light,args=(data,))
                    thread_led.start()
                elif cmd.CMD_HEAD in data:
                    self.head_angle=int(data[1])
                    self.servo.setServoAngle(15,self.head_angle)
                elif cmd.CMD_SONIC in data:
                    command=cmd.CMD_SONIC+'#'+str(self.sonic.get_distance())+"\n"
                    self.send_data(self.connection1,command)
                elif cmd.CMD_POWER in data:
                    self.measuring_voltage(self.connection1)
                elif cmd.CMD_WORKING_TIME in data: 
                    if self.control.move_timeout!=0 and self.control.relax_flag==True:
                        if self.control.move_count > self.control.run_time_limit:
                            command=cmd.CMD_WORKING_TIME+'#'+str(self.control.run_time_limit)+'#'+str(round(self.control.move_count-self.control.run_time_limit))+"\n"
                        else:
                            if self.control.move_count==0:
                                command=cmd.CMD_WORKING_TIME+'#'+str(round(self.control.move_count))+'#'+str(round((time.time()-self.control.move_timeout)+60))+"\n"
                            else:
                                command=cmd.CMD_WORKING_TIME+'#'+str(round(self.control.move_count))+'#'+str(round(time.time()-self.control.move_timeout))+"\n"
                    else:
                        command=cmd.CMD_WORKING_TIME+'#'+str(round(self.control.move_count))+'#'+str(0)+"\n"
                    self.send_data(self.connection1,command)
                elif cmd.CMD_CALIBRATION in data and len(data) > 1 and data[1] == 'current':
                    if self.control.current_pose_valid:
                        values=[]
                        for point in self.control.point:
                            values.extend([str(round(value)) for value in point])
                        command=cmd.CMD_CALIBRATION+'#current#'+'#'.join(values)+"\n"
                    else:
                        command=cmd.CMD_CALIBRATION+'#unavailable\n'
                    self.send_data(self.connection1,command)
                else:
                    self.control.order=data
                    self.control.timeout=time.time()

        try:    
            stop_thread(thread_power)
        except:
            pass
        try:    
            stop_thread(thread_led)
        except:
            pass
        self.control.relax_flag=False
        self.control.order[0]=cmd.CMD_RELAX
        

if __name__ == '__main__':
    pass
    
