# This is a sample Python script.
from api_client.models import ClientError


# Press Shift+F10 to execute it or replace it with your code.
# Press Double Shift to search everywhere for classes, files, tool windows, actions, and settings.


def print_hi(name):
    # Use a breakpoint in the code line below to debug your script.
    print(f'Hi, {name}')  # Press Ctrl+F8 to toggle the breakpoint.


# Press the green button in the gutter to run the script.
if __name__ == '__main__':
    try:
        1 / 0
    except ZeroDivisionError:
        # 只抛出业务异常，切断原始异常链
        raise ClientError("请求失败（非超时网络错误），未重试。") from None

# See PyCharm help at https://www.jetbrains.com/help/pycharm/
