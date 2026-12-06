"""Copy the configuration and add a local HTTP entry point for the platform test."""

import argparse
import shutil
from pathlib import Path
from xml.etree import ElementTree as ET

SOURCE = Path(__file__).resolve().parents[1] / "configuration"
NS = "http://v8.1c.ru/8.3/MDClasses"

FIXTURE = """
Функция ТестДиспетчераPOST(Запрос)
	Попытка
		Действие = Запрос.ПараметрыURL.Получить("action");
		Результат = Новый Структура("ok", Истина);
		Если Действие = "prepare" Тогда
			Результат = ЗаполнитьСценарий();
		ИначеЕсли Действие = "reject" Тогда
			ПроверитьОтказыИПерепроведение();
		ИначеЕсли Действие = "receive" Тогда
			ПровестиПоступление(3);
		ИначеЕсли Действие = "receive_partial" Тогда
			ПровестиПоступление(2);
		ИначеЕсли Действие = "ship" Тогда
			ПроверитьОтгрузкуИОтмену();
		ИначеЕсли Действие = "reset" Тогда
			СброситьПоступление();
		Иначе
			Возврат ОшибкаJSON(404, "fixture_action", "Неизвестный шаг теста.");
		КонецЕсли;
		Возврат ОтветJSON(200, Результат);
	Исключение
		ДанныеОшибки = ИнформацияОбОшибке();
		Возврат ОшибкаJSON(500, "fixture_failure", ПодробноеПредставлениеОшибки(ДанныеОшибки));
	КонецПопытки;
КонецФункции
"""


def element(parent: ET.Element, name: str, text: str | None = None, **attrs: str) -> ET.Element:
    child = ET.SubElement(parent, f"{{{NS}}}{name}", attrs)
    child.text = text
    return child


def prepare(target: Path) -> None:
    if target.exists() or target.resolve().is_relative_to(SOURCE):
        raise SystemExit("Pass a new directory outside the configuration source.")
    shutil.copytree(SOURCE, target)
    service = target / "HTTPServices/AiGateway.xml"
    tree = ET.parse(service)
    root = tree.getroot()
    ET.register_namespace("", NS)
    ET.register_namespace("v8", "http://v8.1c.ru/8.1/data/core")
    templates = root.find(f".//{{{NS}}}ChildObjects")
    assert templates is not None
    template = element(templates, "URLTemplate", uuid="0b7fa6ea-1df2-45c1-bc18-12bf8727a401")
    props = element(template, "Properties")
    element(props, "Name", "ТестДиспетчера")
    element(props, "Template", "/__dispatch_fixture/{action}")
    methods = element(template, "ChildObjects")
    method = element(methods, "Method", uuid="0b7fa6ea-1df2-45c1-bc18-12bf8727a402")
    props = element(method, "Properties")
    element(props, "Name", "POST")
    element(props, "HTTPMethod", "POST")
    element(props, "Handler", "ТестДиспетчераPOST")
    ET.indent(tree, space="\t")
    tree.write(service, encoding="utf-8", xml_declaration=True)
    module = target / "HTTPServices/AiGateway/Ext/Module.bsl"
    bsl = (Path(__file__).with_name("DispatchScenario.bsl")).read_text(encoding="utf-8-sig")
    with module.open("a", encoding="utf-8") as file:
        file.write("\n" + FIXTURE + "\n" + bsl)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    prepare(parser.parse_args().target)
