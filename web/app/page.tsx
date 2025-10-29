import homeSrc from "../public/images/1.jpg";
import Hero from "@/components/hero";

export default function Home() {
  return (
    <Hero imageUrl={homeSrc} altTxt="Home" content="Welcome to my Web"/>
  );
}
